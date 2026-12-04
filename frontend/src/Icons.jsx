import React from 'react'

const paths = {
  plus: 'M12 5v14M5 12h14',
  book: 'M5 4h13v16H6a2 2 0 0 1-2-2V6a2 2 0 0 1 1-2Zm0 13h13M8 5v7l2-1.5 2 1.5V5',
  branch: 'M7 6v12m1-5c7 0 9-2 9-6M7 3a2 2 0 1 0 0 4 2 2 0 0 0 0-4Zm0 14a2 2 0 1 0 0 4 2 2 0 0 0 0-4ZM17 3a2 2 0 1 0 0 4 2 2 0 0 0 0-4Z',
  task: 'M6 4h12v16H6zM9 9h6m-6 4h4',
  analyst: 'm3 17 4-6 4 3 6-9 4 3M3 21h18',
  developer: 'm7 7-5 5 5 5m10-10 5 5-5 5m-4-14-2 18',
  reviewer: 'm4 8 8-4 8 4v5c0 3-4 6-8 8-4-2-8-5-8-8Zm4 4 3 3 5-6',
  external: 'M14 4h6v6m0-6L10 14m0-9H5v14h14v-5',
  menu: 'M3 6h18M3 12h18M3 18h18',
  play: 'm8 5 11 7-11 7z',
}

export function Icon({ name, className }) {
  return <svg className={className} width="17" height="17" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={paths[name]} />
  </svg>
}

export function Brand() {
  return <div className="brand"><span className="brand-symbol" aria-hidden="true">
    <svg viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinejoin="round">
      <path d="m3 11 13-7 13 7-13 7zM3 16l13 7 13-7M3 21l13 7 13-7" />
    </svg>
  </span><span className="brand-name">Репограф</span></div>
}
