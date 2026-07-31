import {Handle, Position, type Node, type NodeProps} from '@xyflow/react'

export type UnitNodeData = {
  label: string
  unitType: string
  inletPorts: string[]
  outletPorts: string[]
  connectedInlets: string[]
  connectedOutlets: string[]
}

export type UnitFlowNode = Node<UnitNodeData, 'unit'>

function portPosition(index: number, count: number): string {
  return `${((index + 1) / (count + 1)) * 100}%`
}

export default function UnitNode({data}: NodeProps<UnitFlowNode>) {
  return (
    <div className={`unit-card unit-${data.unitType}`}>
      <span className="unit-kind">{data.unitType}</span>
      <strong>{data.label}</strong>

      {data.inletPorts.map((port, index) => (
        <div
          className="port-label port-label-in"
          style={{top: portPosition(index, data.inletPorts.length)}}
          key={`in-${port}`}
        >
          <Handle
            id={port}
            type="target"
            position={Position.Left}
            className={data.connectedInlets.includes(port) ? 'port-connected' : ''}
          />
          <span>{port}</span>
        </div>
      ))}

      {data.outletPorts.map((port, index) => (
        <div
          className="port-label port-label-out"
          style={{top: portPosition(index, data.outletPorts.length)}}
          key={`out-${port}`}
        >
          <span>{port}</span>
          <Handle
            id={port}
            type="source"
            position={Position.Right}
            className={data.connectedOutlets.includes(port) ? 'port-connected' : ''}
          />
        </div>
      ))}
    </div>
  )
}
