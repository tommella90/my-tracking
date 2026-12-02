import { Link } from 'react-router-dom'
import { charts } from '../charts'

export default function Home() {
  return (
    <section>
      <p className="lede">Health data charts, served by the FastAPI backend (/api).</p>
      {charts.length === 0 ? (
        <p>No charts yet.</p>
      ) : (
        <ul className="chart-list">
          {charts.map((c) => (
            <li key={c.path}>
              <Link className="chart-link" to={c.path}>
                <span className="chart-title">{c.title}</span>
                <span className="chart-desc">{c.description}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
