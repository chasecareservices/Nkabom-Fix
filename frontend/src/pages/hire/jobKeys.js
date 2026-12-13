/** The secret key for each job the customer posted from this phone, so they can reopen it later. */
export const jobKeyStore = {
  get: (code) => localStorage.getItem(`nkabom_job_${code}`),
  set: (code, key) => localStorage.setItem(`nkabom_job_${code}`, key),
  all: () => Object.keys(localStorage).filter((k) => k.startsWith('nkabom_job_')).map((k) => k.slice(11)),
}
