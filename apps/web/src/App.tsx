import { Providers } from './app/providers'
import { RouterRoot } from './app/router'

export default function App() {
  return (
    <Providers>
      <RouterRoot />
    </Providers>
  )
}
