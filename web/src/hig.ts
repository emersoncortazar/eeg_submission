// Gives each table cell inside `.hig .scroll` its column name, so hig.css can show the name on a phone,
// where each row becomes a card. Display only: nothing about the data or the buttons changes.
import { useEffect } from 'react'
import './hig.css'

export function useCellLabels() {
  useEffect(() => {
    document.querySelectorAll<HTMLTableElement>('.hig .scroll table').forEach(table => {
      table.setAttribute('data-cards', '')
      const names = Array.from(table.querySelectorAll('thead th')).map(th => th.textContent?.trim() ?? '')
      table.querySelectorAll('tbody tr').forEach(tr => {
        Array.from(tr.children).forEach((td, i) => {
          if (td.getAttribute('data-label') !== (names[i] ?? '')) td.setAttribute('data-label', names[i] ?? '')
        })
      })
    })
  })
}
