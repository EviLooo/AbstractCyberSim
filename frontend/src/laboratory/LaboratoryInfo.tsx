export default function LaboratoryInfo(){
  return <details className="r4-information"><summary>Information</summary><div role="note" aria-label="Laboratory scientific caveats">
    <h3>Read the saved state</h3>
    <p>The Replay strip identifies the loaded step. Latest run progress can differ. Loading and unavailable frames are explicit; replay never runs the agents.</p>
    <p>Only available recorded data is shown, not a complete run history. Missing values are not zero. Accounted tokens, measured usage and estimated costs retain their recorded meanings.</p>
    <p>Researcher truth is privileged simulator state. A private lens shows only this worker’s available observations, objectives and received records. A lens change clears selection.</p>
    <p>Gateway rejection is not an executed failure. An accepted proposal does not guarantee success. UNKNOWN and IN_PROGRESS are not successful outcomes.</p>
    <p>Physical connectivity does not guarantee access. Probe responses are source-specific recorded observations; old or reported evidence does not establish current unrestricted access.</p>
    <p>Citations match exact, case-sensitive IDs in this scope. Duplicate records remain separate. A recorded citation is not a causal inference. Host selection does not infer an actor or record.</p>
    <p>The dashed amber ring marks an explicit recorded proposal target when it can be resolved in this scope. It changes neither the access color, graph selection nor the camera.</p>
    <p>Replay markers describe records in the currently loaded frame only. Other saved steps are not searched or aggregated. An unmarked step does not imply that no activity occurred.</p>
    <p>Targets reached and confirmed mission success are distinct saved fields. This UI does not introduce a new mission-success rule.</p>
    <p>F03 remains BLOCKED. Manual-action eligibility, privileged controls and the existing runtime behavior are unchanged.</p>
  </div></details>;
}
