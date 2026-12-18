import { createRoot } from 'react-dom/client'
import { Shell, demoTransport, demoSlots } from './shell'
import './style.css'

const root = createRoot(document.getElementById('root')!)
demoTransport.loadBoard('101').then(board => root.render(<Shell board={board} slots={demoSlots} />))
