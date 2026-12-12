/** Nkabom ("unity" in Twi) mark: a path that rises, meets and closes on a gold point, like a report closed by a fix. */
export default function Logo({ size = 34, light = false, tagline = true, mark = false }) {
  return (
    <span className="brand" translate="no">
      <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true">
        <rect width="64" height="64" rx="16" fill={light ? '#e8a317' : '#0e6b57'} />
        <path d="M18 44V20l14 14 14-14v24" fill="none" stroke={light ? '#062a22' : '#fff'} strokeWidth="6"
          strokeLinecap="round" strokeLinejoin="round" />
        <circle cx="32" cy="48" r="4.5" fill={light ? '#062a22' : '#e8a317'} />
      </svg>
      {!mark && <span>Nkabom Fix{tagline && <small>Neighbourhood repairs, tracked</small>}</span>}
    </span>
  )
}
