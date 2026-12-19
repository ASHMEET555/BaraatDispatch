import { createRoot } from 'react-dom/client'
import { Shell, demoTransport, type Slots } from './shell'
import { ArrivalHealth, DriverPage, GuestPage, createHttpPeopleClient, defaultMockPeopleClient } from './people/index'
import { cloudConfig, isCloudConfigured } from './cloud/index'
import './style.css'

const useLiveCloud =
  typeof window !== 'undefined' &&
  new URLSearchParams(window.location.search).get('mode') === 'cloud' &&
  isCloudConfigured()

const peopleTransport = useLiveCloud
  ? createHttpPeopleClient(`${cloudConfig.apiBaseUrl}/v1`)
  : defaultMockPeopleClient

const wiredSlots: Slots = {
  DriverPage: () => <DriverPage transport={peopleTransport} />,
  GuestPage: () => <GuestPage transport={peopleTransport} />,
  ArrivalHealth: () => <ArrivalHealth transport={peopleTransport} />,
}

const root = createRoot(document.getElementById('root')!)
demoTransport.loadBoard('101').then(board => root.render(<Shell board={board} slots={wiredSlots} />))
