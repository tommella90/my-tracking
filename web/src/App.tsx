import { BrowserRouter, Link, Route, Routes } from 'react-router-dom'
import { charts } from './charts'
import Home from './pages/Home'
import './App.css'

function App() {
  return (
    <BrowserRouter>
      <main className="app">
        <header className="app-header">
          <h1>
            <Link className="home-link" to="/">
              myTracking
            </Link>
          </h1>
        </header>
        <Routes>
          <Route path="/" element={<Home />} />
          {charts.map(({ path, component: Component }) => (
            <Route key={path} path={path} element={<Component />} />
          ))}
          <Route path="*" element={<Home />} />
        </Routes>
      </main>
    </BrowserRouter>
  )
}

export default App
