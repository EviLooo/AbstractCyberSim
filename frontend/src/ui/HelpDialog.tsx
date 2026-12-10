import {useEffect,useRef} from 'react';
import {X} from 'lucide-react';

export default function HelpDialog({onClose}:{onClose:()=>void}) {
  const dialog=useRef<HTMLDialogElement>(null);
  const close=useRef<HTMLButtonElement>(null);
  useEffect(()=>{
    const node=dialog.current!;
    const previous=document.activeElement;
    if(typeof node.showModal==='function')node.showModal();
    else node.open=true;
    close.current?.focus();
    return ()=>{
      if(typeof node.close==='function')node.close();
      if(previous instanceof HTMLElement&&previous.isConnected)previous.focus();
    };
  },[]);
  return <dialog className="help-modal workbench-help-dialog" ref={dialog} aria-labelledby="workbench-help-title"
    onKeyDown={event=>{if(event.key==='Escape'){event.preventDefault();event.stopPropagation();onClose();}}}
    onCancel={event=>{event.preventDefault();onClose();}} onClick={event=>{if(event.target===event.currentTarget)onClose();}}>
    <section>
      <div className="modal-heading"><h2 id="workbench-help-title">Follow the simulation</h2><button ref={close} className="icon-button" aria-label="Close help" onClick={onClose}><X size={19}/></button></div>
      <ol>
        <li><strong>Start:</strong> choose a challenge and team. Creating an environment leaves it paused. Step advances one simulation step; Run lets agents continue.</li>
        <li><strong>Review:</strong> open a saved run from Run history or Experiments. Replay reads a saved step without running agents. Compare the loaded step with the latest step.</li>
        <li><strong>Inspect:</strong> select a node on the map for its details or focus an agent to narrow the Case File. The knowledge lens is separate and limits which records can be shown.</li>
        <li><strong>Trace:</strong> start in Actions, then open an evidence citation to reveal all exact matches in the loaded frame and lens. Messages, Evidence and Timeline keep their saved records and technical details.</li>
      </ol>
    </section>
  </dialog>;
}
