// Renders every flyer and both videos into marketing/out/.
//
//   node marketing/build.mjs            everything
//   node marketing/build.mjs flyers     flyers only
//   node marketing/build.mjs video      videos only
//   node marketing/build.mjs test       pilot-test WhatsApp ads and the pilot video only
//
// Needs Playwright with Chromium, ffmpeg, and Python 3 with qrcode and numpy (see README.md).
// Change the web address or WhatsApp number in config.json, then run this again.
import { createRequire } from 'module'
import { execFileSync, spawn } from 'child_process'
import { mkdirSync, readFileSync, rmSync } from 'fs'
import { dirname, join } from 'path'
import { fileURLToPath, pathToFileURL } from 'url'

const require = createRequire(import.meta.url)
const { chromium } = require('playwright')
const ROOT = dirname(fileURLToPath(import.meta.url))
const OUT = join(ROOT, 'out')
const CONFIG = JSON.parse(readFileSync(join(ROOT, 'config.json'), 'utf8'))
const what = process.argv[2] || 'all'
const FPS = 30
const FLYERS = ['report', 'hire', 'join']

mkdirSync(join(OUT, 'print'), { recursive: true })
mkdirSync(join(OUT, 'social'), { recursive: true })
mkdirSync(join(OUT, 'video'), { recursive: true })
mkdirSync(join(OUT, 'test-ads'), { recursive: true })
execFileSync('python3', [join(ROOT, 'tools', 'qr.py')], { stdio: 'inherit' })

const browser = await chromium.launch()
const page = async (viewport, scale = 1) => {
  const p = await browser.newPage({ viewport, deviceScaleFactor: scale })
  await p.addInitScript((c) => { window.CONFIG = c }, CONFIG)
  p.on('pageerror', (e) => { throw e })
  return p
}
const url = (file, query) => `${pathToFileURL(join(ROOT, file))}?${new URLSearchParams(query)}`

if (what === 'all' || what === 'flyers') {
  for (const f of FLYERS) {
    // A4: a print-ready PDF plus a sharp PNG for sharing.
    const p = await page({ width: 794, height: 1123 }, 3)
    await p.goto(url('flyers.html', { f, size: 'a4' }))
    await p.evaluate(() => document.fonts.ready)
    await p.screenshot({ path: join(OUT, 'print', `${f}-A4.jpg`), type: 'jpeg', quality: 90 })
    await p.pdf({ path: join(OUT, 'print', `${f}-A4.pdf`), width: '210mm', height: '297mm', printBackground: true, pageRanges: '1' })
    await p.close()
    for (const [size, w, h] of [['square', 1080, 1080], ['story', 1080, 1920]]) {
      const s = await page({ width: w, height: h })
      await s.goto(url('flyers.html', { f, size }))
      await s.evaluate(() => document.fonts.ready)
      await s.screenshot({ path: join(OUT, 'social', `${f}-${size}.jpg`), type: 'jpeg', quality: 90 })
      await s.close()
    }
    console.log('flyer', f)
  }
  // The three A4 flyers in one PDF, for the print shop.
  execFileSync('python3', ['-c', `
import sys
from pypdf import PdfWriter
w = PdfWriter()
for f in sys.argv[2:]: w.append(f)
w.write(sys.argv[1])`, join(OUT, 'print', 'all-flyers-A4.pdf'), ...FLYERS.map((f) => join(OUT, 'print', `${f}-A4.pdf`))], { stdio: 'inherit' })
}

if (what === 'all' || what === 'test') {
  for (const ad of ['residents', 'fixers']) {
    for (const [size, w, h] of [['story', 1080, 1920], ['square', 1080, 1080]]) {
      const s = await page({ width: w, height: h })
      await s.goto(url('test-ads.html', { ad, size }))
      await s.evaluate(() => document.fonts.ready)
      await s.screenshot({ path: join(OUT, 'test-ads', `pilot-${ad}-${size}.jpg`), type: 'jpeg', quality: 90 })
      await s.close()
    }
    console.log('test ad', ad)
  }
}

const VIDEOS = [
  ['video', 'v', 1080, 1920, 'nkabom-fix-promo-vertical', {}],
  ['video', 'h', 1920, 1080, 'nkabom-fix-promo-landscape', {}],
  ['test', 'v', 1080, 1920, 'nkabom-fix-pilot-test-vertical', { pilot: '1' }],
]
const videos = VIDEOS.filter(([group]) => what === 'all' || what === group)
if (videos.length) {
  const music = join(OUT, 'music.wav')
  for (const [group, fmt, w, h, name, extra] of videos) {
    const dir = group === 'test' ? 'test-ads' : 'video'
    const p = await page({ width: w, height: h })
    await p.goto(url('video.html', { fmt, ...extra }))
    await p.evaluate(() => window.ready)
    const duration = await p.evaluate(() => window.DURATION)
    execFileSync('python3', [join(ROOT, 'tools', 'music.py'), String(duration)], { stdio: 'inherit' })
    rmSync(music, { force: true })
    execFileSync('mv', [join(ROOT, 'assets', 'music.wav'), music])
    const file = join(OUT, dir, `${name}.mp4`)
    const ff = spawn('ffmpeg', ['-y', '-v', 'error', '-f', 'image2pipe', '-framerate', String(FPS), '-c:v', 'mjpeg', '-i', '-',
      '-i', music, '-c:v', 'libx264', '-preset', 'slow', '-crf', '20', '-pix_fmt', 'yuv420p', '-profile:v', 'high',
      '-c:a', 'aac', '-b:a', '160k', '-shortest', '-movflags', '+faststart', file], { stdio: ['pipe', 'inherit', 'inherit'] })
    const frames = Math.round(duration * FPS)
    for (let i = 0; i < frames; i++) {
      await p.evaluate((t) => window.render(t), i / FPS)
      const jpg = await p.screenshot({ type: 'jpeg', quality: 94 })
      if (!ff.stdin.write(jpg)) await new Promise((r) => ff.stdin.once('drain', r))
      if (i % (FPS * 5) === 0) console.log(`video ${fmt} ${(i / FPS).toFixed(0)}s / ${duration}s`)
    }
    ff.stdin.end()
    await new Promise((resolve, reject) => ff.on('close', (c) => (c ? reject(new Error(`ffmpeg ${c}`)) : resolve())))
    // A still to use as the video's thumbnail or cover.
    await p.evaluate(() => window.render(window.DURATION - 1))
    await p.screenshot({ path: join(OUT, dir, `${name}-cover.jpg`), type: 'jpeg', quality: 90 })
    await p.close()
    console.log('video', file)
  }
  rmSync(music, { force: true })
}
await browser.close()
