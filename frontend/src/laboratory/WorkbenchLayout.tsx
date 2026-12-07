import type { ReactNode } from 'react';

// One persistent subtree: viewport changes only its CSS layout, never its identity.
export default function WorkbenchLayout({graph, inspector, investigation}: {
  graph: ReactNode; inspector: ReactNode; investigation: ReactNode;
}) {
  return <div className="lab-layout workbench-layout">
    <div className="workbench-map">{graph}</div>
    <div className="workbench-casefile">{inspector}{investigation}</div>
  </div>;
}
