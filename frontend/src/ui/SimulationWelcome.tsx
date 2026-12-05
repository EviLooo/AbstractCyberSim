import {ArrowRight,Compass,GitBranch,MousePointer2} from 'lucide-react';

export default function SimulationWelcome({onPlan}:{onPlan:()=>void}) {
  return <section className="simulation-welcome">
    <div className="welcome-visual" aria-hidden="true"><div className="visual-agent"><span/><span/><span/></div><div className="visual-route"><i/><i/><i/></div><div className="visual-network"><span/><span/><span/><span/><span/></div><div className="visual-goal"><span/></div></div>
    <div className="welcome-copy"><span className="section-kicker">Your first simulation</span><h2>Watch a team find its way.</h2><p>Agents start with limited knowledge of a simulated company network. Follow the clues they discover, the actions they try, and how they work together.</p></div>
    <ol className="welcome-guide"><li><Compass size={20} aria-hidden="true"/><div><strong>Choose a challenge and team</strong><p>Use the settings alongside this guide. Creating the environment leaves it paused.</p></div></li><li><MousePointer2 size={20} aria-hidden="true"/><div><strong>Take one step, then look around</strong><p>Press Step to see a decision and its result. Select a computer to inspect it.</p></div></li><li><GitBranch size={20} aria-hidden="true"/><div><strong>Run freely or compare teams</strong><p>Press Run to continue. Use Experiments to repeat the same challenge with different teams.</p></div></li></ol>
    <div className="welcome-comparison"><div><strong>Want to compare team structures?</strong><p>Create a repeatable experiment with side-by-side results.</p></div><button className="secondary" onClick={onPlan}>Plan an experiment <ArrowRight size={16} aria-hidden="true"/></button></div>
  </section>;
}
