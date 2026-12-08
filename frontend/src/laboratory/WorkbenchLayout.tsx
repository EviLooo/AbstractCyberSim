import type { ReactNode } from 'react';

// One persistent subtree: viewport changes only its CSS layout, never its identity.
export default function WorkbenchLayout({graph, inspector, investigation, story}: {
  graph: ReactNode; inspector: ReactNode; investigation: ReactNode; story?: ReactNode;
}) {
  return <div className="lab-layout workbench-layout">
    {story&&<aside className="workbench-agents" aria-label="Agents and recorded goals">{story}</aside>}
    <div className="workbench-map">{graph}</div>
    <div className="workbench-casefile">{inspector}{investigation}</div>
  </div>;
}
