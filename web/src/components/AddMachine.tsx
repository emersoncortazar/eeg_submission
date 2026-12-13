// On the Desk: the one line that puts a GPU server on the board.
import { joinInfo } from '../api'
import { PasteLine } from './PasteLine'
import { useLoad } from '../useLoad'

export function AddMachine() {
  const info = useLoad(joinInfo, [])
  if (!info.data) return null
  return <PasteLine code={info.data.join_code ?? ''} />
}
