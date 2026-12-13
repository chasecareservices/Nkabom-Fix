import { useCallback, useEffect, useState } from 'react'
import { api } from '../../api.js'

/**
 * Generic list + inline edit + add form for a config resource.
 *
 * fields: [{ key, label, type: 'text'|'number'|'checkbox'|'select'|'json'|'textarea'|'password'|'date',
 *            options?: [{value,label}], createOnly?, editOnly?, listOnly?, required?, placeholder?, help? }]
 * toBody(form, isNew) builds the request body; defaults to copying field values.
 * fromRow(row) turns a listed row into form values (e.g. to flatten a nested object).
 */
export default function ConfigTable({ title, path, fields, empty, toBody, fromRow, display, canDelete, intro, rowNote }) {
  const [rows, setRows] = useState([])
  const [editing, setEditing] = useState(null) // row id, or 'new'
  const [form, setForm] = useState({})
  const [error, setError] = useState('')
  const [flash, setFlash] = useState('')

  const load = useCallback(() => api(path).then(setRows).catch((e) => setError(e.message)), [path])
  useEffect(() => { load() }, [load])

  const start = (row) => {
    setError('')
    setFlash('')
    if (row === 'new') {
      setEditing('new')
      setForm({ ...empty })
    } else {
      setEditing(row.id)
      const f = fromRow ? fromRow(row) : { ...row }
      for (const fld of fields) if (fld.type === 'json') f[fld.key] = row[fld.key] ? JSON.stringify(row[fld.key], null, 2) : ''
      setForm(f)
    }
  }

  const build = (isNew) => {
    const body = {}
    for (const fld of fields) {
      if ((fld.createOnly && !isNew) || (fld.editOnly && isNew) || fld.listOnly) continue
      let v = form[fld.key]
      if (fld.type === 'number') v = v === '' || v == null ? null : Number(v)
      if (fld.type === 'select' && fld.numeric) v = v === '' || v == null ? null : Number(v)
      if (fld.type === 'select' && !fld.numeric && v === '') v = null
      if (fld.type === 'date' && !v) v = null
      if (fld.type === 'checkbox') v = Boolean(v)
      if (fld.type === 'password' && !v) continue
      if (fld.type === 'json') {
        if (!v || !String(v).trim()) v = null
        else v = JSON.parse(v) // caller catches
      }
      body[fld.key] = v
    }
    return toBody ? toBody(body, isNew) : body
  }

  const save = async (e) => {
    e.preventDefault()
    setError('')
    const isNew = editing === 'new'
    let body
    try {
      body = build(isNew)
    } catch {
      return setError('The JSON field is not valid JSON.')
    }
    try {
      await api(isNew ? path : `${path}/${editing}`, { method: isNew ? 'POST' : 'PATCH', body })
      setEditing(null)
      setFlash(isNew ? 'Added.' : 'Saved.')
      load()
    } catch (err) {
      setError(err.message)
    }
  }

  const remove = async (row) => {
    if (!window.confirm('Delete this entry?')) return
    try {
      await api(`${path}/${row.id}`, { method: 'DELETE' })
      setFlash('Deleted.')
      load()
    } catch (err) {
      setError(err.message)
    }
  }

  const visible = fields.filter((f) => f.showInList || (!f.createOnly && !f.editOnly && f.type !== 'json' && f.type !== 'password' && !f.hideInList))
  const shown = (row, f) => {
    if (display?.[f.key]) return display[f.key](row)
    const v = row[f.key]
    if (f.type === 'checkbox') return v ? 'Yes' : 'No'
    if (f.type === 'select') return f.options.find((o) => String(o.value) === String(v ?? ''))?.label ?? (v ?? '—')
    return v ?? '—'
  }

  const editor = (
    <form className="card subform-card" onSubmit={save}>
      <h3>{editing === 'new' ? `Add ${title.toLowerCase().replace(/s$/, '')}` : 'Edit'}</h3>
      <div className="form-grid">
        {fields.map((f) => {
          if ((f.createOnly && editing !== 'new') || (f.editOnly && editing === 'new') || f.listOnly) return null
          const val = form[f.key] ?? ''
          const set = (v) => setForm({ ...form, [f.key]: v })
          const wide = f.type === 'json' || f.type === 'textarea'
          return (
            <label key={f.key} className={wide || f.wideRow ? 'wide' : f.type === 'checkbox' ? 'inline' : ''}>
              {f.type === 'checkbox' && <input type="checkbox" checked={Boolean(val)} onChange={(e) => set(e.target.checked)} />}
              {f.label}
              {f.type === 'select' && (
                <select value={val ?? ''} onChange={(e) => set(e.target.value)} required={f.required}>
                  {!f.required && <option value="">—</option>}
                  {f.required && val === '' && <option value="">Choose…</option>}
                  {f.options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                </select>
              )}
              {['text', 'number', 'password', 'date'].includes(f.type) && (
                <input type={f.type} value={val} onChange={(e) => set(e.target.value)} required={f.required}
                  placeholder={f.placeholder} autoComplete={f.type === 'password' ? 'new-password' : undefined} />
              )}
              {(f.type === 'json' || f.type === 'textarea') && (
                <textarea rows={f.type === 'json' ? 6 : 3} value={val} onChange={(e) => set(e.target.value)}
                  placeholder={f.placeholder} className={f.type === 'json' ? 'mono' : ''} />
              )}
              {f.help && <span className="small muted">{f.help}</span>}
            </label>
          )
        })}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="row">
        <button className="primary">Save</button>
        <button type="button" className="secondary" onClick={() => setEditing(null)}>Cancel</button>
      </div>
    </form>
  )

  return (
    <section>
      <div className="row space">
        <h2>{title}</h2>
        {editing === null && <button className="primary small" onClick={() => start('new')}>+ Add</button>}
      </div>
      {intro && <p className="muted small">{intro}</p>}
      {flash && <p className="notice" role="status">{flash}</p>}
      {error && editing === null && <p className="error" role="alert">{error}</p>}
      {editing !== null && editor}
      {rowNote}
      <div className="table-wrap">
        <table>
          <thead><tr>{visible.map((f) => <th key={f.key}>{f.label}</th>)}<th><span className="sr-only">Actions</span></th></tr></thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} className={row.active === false || row.status === 'disabled' ? 'inactive' : ''}>
                {visible.map((f) => <td key={f.key}>{String(shown(row, f))}</td>)}
                <td className="nowrap">
                  <button className="link small" onClick={() => start(row)}>Edit</button>
                  {canDelete && <> · <button className="link small" onClick={() => remove(row)}>Delete</button></>}
                </td>
              </tr>
            ))}
            {!rows.length && <tr><td colSpan={visible.length + 1} className="muted">Nothing configured yet.</td></tr>}
          </tbody>
        </table>
      </div>
    </section>
  )
}
