// The site's footer: where numbers come from. Adding a GPU server is on the Desk, under Machines.
import { Link } from 'react-router-dom'
import { W } from '../words'
import '../hig.css'

export function AddFooter() {
  return (
    <footer className="site-foot hig">
      <nav className="foot-links"><Link to="/about">{W.footer.about}</Link></nav>
    </footer>
  )
}
