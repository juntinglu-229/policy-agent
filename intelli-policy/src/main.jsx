import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.jsx'

createRoot(document.getElementById('root')).render(
  // 暂时移除 StrictMode 以避免开发环境下的双重渲染
  // <StrictMode>
    <App />
  // </StrictMode>,
)
