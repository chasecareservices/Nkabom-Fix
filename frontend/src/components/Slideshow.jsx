import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, ChevronLeft, ChevronRight, Pause, Play } from 'lucide-react'

const reducedMotion = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

/**
 * Photo slideshow that moves on by itself every few seconds.
 * Accessible carousel pattern: a pause button that comes first, previous/next and dot buttons,
 * stops while the pointer or keyboard focus is on it, swipes on phones, and does not move at all
 * for people who asked their phone for reduced motion (WCAG 2.2.2).
 */
export default function Slideshow({ slides, label, interval = 6000 }) {
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(() => !reducedMotion())
  const [hold, setHold] = useState(false) // pointer or focus inside
  const touch = useRef(null)
  const count = slides.length

  const go = useCallback((i) => setIndex(((i % count) + count) % count), [count])

  useEffect(() => {
    if (!playing || hold || count < 2) return undefined
    const t = setTimeout(() => go(index + 1), interval)
    return () => clearTimeout(t)
  }, [playing, hold, index, interval, go, count])

  const onTouchEnd = (e) => {
    if (touch.current == null) return
    const dx = e.changedTouches[0].clientX - touch.current
    touch.current = null
    if (Math.abs(dx) > 40) { go(index + (dx < 0 ? 1 : -1)); setPlaying(false) }
  }

  return (
    <section className="slideshow" aria-roledescription="carousel" aria-label={label}
      onMouseEnter={() => setHold(true)} onMouseLeave={() => setHold(false)}
      onFocus={() => setHold(true)} onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setHold(false) }}>
      <div className="slide-controls">
        <button type="button" className="slide-btn" onClick={() => setPlaying((p) => !p)}
          aria-label={playing ? 'Stop the slideshow' : 'Play the slideshow'}>
          {playing ? <Pause size={18} aria-hidden="true" /> : <Play size={18} aria-hidden="true" />}
        </button>
      </div>
      <div className="slide-viewport" onTouchStart={(e) => { touch.current = e.touches[0].clientX }} onTouchEnd={onTouchEnd}>
        <div className="slide-track" style={{ transform: `translateX(-${index * 100}%)` }}
          aria-live={playing && !hold ? 'off' : 'polite'}>
          {slides.map((s, i) => (
            <div key={s.src} className="slide" role="group" aria-roledescription="slide"
              aria-label={`${i + 1} of ${count}`} aria-hidden={i !== index} inert={i !== index}>
              <img src={s.src} alt={s.alt} width={s.width} height={s.height} decoding="async"
                fetchPriority={i === 0 ? 'high' : 'low'} />
              <div className="slide-caption">
                <strong>{s.title}</strong>
                {s.text && <span>{s.text}</span>}
                {s.to && <Link to={s.to} className="slide-link">{s.cta} <ArrowRight size={15} aria-hidden="true" /></Link>}
              </div>
            </div>
          ))}
        </div>
      </div>
      {count > 1 && (
        <div className="slide-nav">
          <button type="button" className="slide-btn" onClick={() => go(index - 1)} aria-label="Previous slide"><ChevronLeft size={20} aria-hidden="true" /></button>
          <div className="slide-dots">
            {slides.map((s, i) => (
              <button type="button" key={s.src} className={`slide-dot ${i === index ? 'on' : ''}`} onClick={() => go(i)}
                aria-label={`Slide ${i + 1}: ${s.title}`} aria-current={i === index ? 'true' : undefined}><span /></button>
            ))}
          </div>
          <button type="button" className="slide-btn" onClick={() => go(index + 1)} aria-label="Next slide"><ChevronRight size={20} aria-hidden="true" /></button>
        </div>
      )}
    </section>
  )
}
