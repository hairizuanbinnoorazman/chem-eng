import {render, screen} from '@testing-library/react'
import {ReactFlowProvider, type NodeProps} from '@xyflow/react'
import {describe, expect, it} from 'vitest'

import UnitNode, {type UnitFlowNode} from './UnitNode'

describe('UnitNode', () => {
  it('renders each named flash port as a separate connection handle', () => {
    const props = {
      id: 'flash',
      type: 'unit',
      data: {
        label: 'flash',
        unitType: 'flash',
        inletPorts: ['in'],
        outletPorts: ['vapor', 'liquid'],
        connectedInlets: ['in'],
        connectedOutlets: ['vapor'],
      },
      selected: false,
      dragging: false,
      draggable: true,
      selectable: true,
      deletable: true,
      zIndex: 0,
      isConnectable: true,
      positionAbsoluteX: 0,
      positionAbsoluteY: 0,
    } as NodeProps<UnitFlowNode>

    const {container} = render(
      <ReactFlowProvider>
        <UnitNode {...props} />
      </ReactFlowProvider>,
    )

    expect(screen.getByText('in')).toBeTruthy()
    expect(screen.getByText('vapor')).toBeTruthy()
    expect(screen.getByText('liquid')).toBeTruthy()
    expect(container.querySelector('[data-handleid="in"]')).toBeTruthy()
    expect(container.querySelector('[data-handleid="vapor"]')?.className)
      .toContain('port-connected')
    expect(container.querySelector('[data-handleid="liquid"]')?.className)
      .not.toContain('port-connected')
  })
})
