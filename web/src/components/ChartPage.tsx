import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

export default function ChartPage(props: {
  title: string
  description: string
  children: ReactNode
}) {
  return (
    <section className="chart-page">
      <Link className="back" to="/">
        All charts
      </Link>
      <h2>{props.title}</h2>
      <p className="lede">{props.description}</p>
      <div className="chart-card">{props.children}</div>
    </section>
  )
}
