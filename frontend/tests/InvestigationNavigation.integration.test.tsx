import {act,cleanup,fireEvent,render,screen,within} from '@testing-library/react';
import {afterEach,expect,test,vi} from 'vitest';
import type {Frame} from '../src/types';
import {createWorkbenchFixture,OWN_HOST,PEER_EVIDENCE} from './fixtures/workbench.mock';
import InvestigationPanel from '../src/InvestigationPanel';
import {InvestigationNavigationProvider,InspectorRecordLinks,useInvestigationNavigation,EvidenceCitations} from '../src/InvestigationNavigation';
import {actorTarget,citationTarget,navigationRecords,recordKey} from '../src/investigationNavigationProjection';
afterEach(()=>{cleanup();vi.restoreAllMocks();});
const fixture=()=>{
 const f:Frame=createWorkbenchFixture().frame;
 f.actions=[{actor:'Red_0',proposal:{action:'Sleep',rationale:'MOCK_ACTION_0',basis_evidence_ids:['test-note-Red_0']},valid:true,rejection:null,outcome:'UNKNOWN',native_action:'MOCK Sleep'}, {actor:'Red_1',proposal:{action:'Sleep',rationale:'MOCK_ACTION_1'},valid:true,rejection:null,outcome:'UNKNOWN',native_action:'MOCK Sleep'}];
 return f;
};
type Props={frame:Frame|null;view?:string;run?:string;selection?:string|null;revision?:string;capture?:(n:ReturnType<typeof useInvestigationNavigation>)=>void};
function Harness({frame,view='truth',run='A',selection='Red_0',revision='stable',capture}:Props){
 const nav=useInvestigationNavigation(frame,view,run,selection,revision);capture?.(nav);
 return <InvestigationNavigationProvider value={nav}>{frame&&selection&&<InspectorRecordLinks frame={frame} view={view} actor={selection} onNavigate={nav.navigate}/>}
 <EvidenceCitations ids={['ABSENT','test-note-Red_0','test-note-Red_1']}/><InvestigationPanel frame={frame} view={view} runId={run}/><button>Unrelated keyboard destination</button></InvestigationNavigationProvider>;
}
const click=(name:RegExp)=>fireEvent.click(screen.getByRole('button',{name}));
const targets=()=>Array.from(document.querySelectorAll<HTMLElement>('[data-record-highlight="true"]'));

test('actor projection is exact for decision keys plus actor, action actor, and inbox recipient; no host/label/coordinator inference',()=>{
 const f=fixture();const original=structuredClone(f);
 f.actions.push({...f.actions[0],actor:'Red_01'});f.messages.push({...f.messages[0],id:'prefix',recipient:'Red_01'});
 expect(actorTarget(f,'truth','Red_0','action')?.keys).toEqual([recordKey('action',0)]);
 expect(actorTarget(f,'truth','Red_0','inbox')?.keys).toHaveLength(2);
 expect(actorTarget(f,'truth','Red_1','inbox')).toBeNull(); // sent BY Red_1, not TO it
 for(const id of ['red_0','Red_','Worker 0',OWN_HOST,'10.0.0.1','Coordinator'])expect(actorTarget(f,'truth',id,'action')).toBeNull();
 f.decisions!.Red_0.actor='Red_1';expect(actorTarget(f,'truth','Red_0','decision')).toBeNull();
 expect(actorTarget(f,'Red_0','Red_1','research')).toBeNull();
 const stable=fixture();navigationRecords(stable,'truth');expect(stable).toEqual(original);
});

test('case-sensitive IDs are a multimap over authorized research records only; no normalization or JSON/host fallback',()=>{
 const f=fixture();const first=f.private_views.Red_0.research_evidence![0];
 first.evidence_id='ID:Case/#[]';f.private_views.Red_0.research_evidence!.push({...first,host:'SECOND',origin:'Red_1'});f.private_views.Red_1.research_evidence![0].evidence_id=first.evidence_id;
 expect(citationTarget(f,'truth',first.evidence_id)?.keys).toHaveLength(3);
 expect(citationTarget(f,'Red_0',first.evidence_id)?.keys).toHaveLength(2); // delivered origin != owner is retained
 for(const id of ['',null,undefined,7,'id:case/#[]','ID:Case/#[] ','ID:Case'])expect(citationTarget(f,'Red_0',id)).toBeNull();
 f.private_views.Red_0.research_evidence=[];
 f.private_views.Red_0.hosts={x:{fields:{},evidence_ids:[first.evidence_id],source:'raw'}};
 expect(citationTarget(f,'Red_0',first.evidence_id)).toBeNull();
});

test('private resolution never reads a peer research array or global messages; missing arrays remain unavailable',()=>{
 const f=fixture();Object.defineProperty(f.private_views.Red_1,'research_evidence',{get(){throw Error('Peer lookup forbidden');}});Object.defineProperty(f,'messages',{get(){throw Error('Global transport forbidden in private');}});
 expect(citationTarget(f,'Red_0','test-note-Red_0')?.keys).toHaveLength(1);
 expect(citationTarget(f,'Red_0','test-note-Red_1')).toBeNull();expect(actorTarget(f,'Red_0','Red_0','inbox')?.keys).toHaveLength(1);
 Reflect.deleteProperty(f.private_views.Red_0,'research_evidence');expect(citationTarget(f,'Red_0','test-note-Red_0')).toBeNull();
});

test('Inspector opens exact actions/decisions without filtering unrelated rows and does not join action to a decision causally',()=>{
 const f=fixture();render(<Harness frame={f}/>);
 click(/^Open actions for Red_0/);expect(targets()).toHaveLength(1);expect(document.activeElement).toBe(targets()[0]);expect(targets()[0].textContent).toContain('MOCK_ACTION_0');expect(document.body.textContent).toContain('MOCK_ACTION_1');
 expect(screen.getByRole('status').textContent).toContain('Other records remain visible');
 click(/^Open decisions for Red_0/);expect(targets()).toHaveLength(1);expect(document.activeElement?.getAttribute('aria-label')).toBe('Decision for Red_0 · highlighted record');expect(screen.getByText(/Red_1 · evidence controller/)).toBeTruthy();
 expect(screen.getByRole('tab',{name:/^Actions/}).getAttribute('aria-selected')).toBe('true');
 expect(document.activeElement?.closest('details')?.open).toBe(true);
 click(/^Clear record highlight$/);expect(targets()).toHaveLength(0);expect(screen.queryByRole('status')).toBeNull();
});

test('recipient-based inbox navigation reveals records beyond latest 12, retains other recipients and opens the highlighted details',()=>{
 const f=fixture();const first=f.messages[0];f.messages=Array.from({length:20},(_,i)=>({...first,id:'message-'+i,recipient:i===0?'Red_0':'Red_1',payload:{text:i===0?'OLDEST_INBOX':'UNRELATED_'+i}}));
 render(<Harness frame={f}/>);click(/^Open addressed messages for Red_0/);
 expect(screen.getByRole('tab',{name:/^Messages/}).getAttribute('aria-selected')).toBe('true');expect(document.querySelectorAll('.message-row')).toHaveLength(20);expect(targets()).toHaveLength(1);
 expect(targets()[0].textContent).toContain('OLDEST_INBOX');expect((targets()[0] as HTMLDetailsElement).open).toBe(true);expect(document.activeElement).toBe(targets()[0]);expect(document.body.textContent).toContain('UNRELATED_19');
});

test('citation navigation reveals all exact duplicate IDs beyond latest 18 and retains nonmatching rows',()=>{
 const f=fixture();const first=f.private_views.Red_0.research_evidence![0];
 f.private_views.Red_0.research_evidence=Array.from({length:22},(_,i)=>({...first,evidence_id:i===0||i===1?'test-note-Red_0':'OTHER_'+i,text:i<2?'OLD_MATCH_'+i:'UNRELATED_RESEARCH_'+i}));
 render(<Harness frame={f}/>);const button=screen.getAllByRole('button',{name:/^Open evidence test-note-Red_0/})[0];
 button.focus();fireEvent.keyDown(button,{key:'Enter'}); // Native activation is covered by click; jsdom does not synthesize it.
 fireEvent.click(button);
 expect(screen.getByRole('tab',{name:'Evidence'}).getAttribute('aria-selected')).toBe('true');expect(targets()).toHaveLength(2);expect(document.activeElement).toBe(targets()[0]);expect(targets()[0].textContent).toContain('OLD_MATCH_0');expect(targets()[1].textContent).toContain('OLD_MATCH_1');
 expect(document.querySelectorAll('[data-record-key^="research-"]')).toHaveLength(23);expect(document.body.textContent).toContain('UNRELATED_RESEARCH_21');expect(screen.getByRole('status').textContent).toContain('not a causal inference');
});

test('missing/case-mismatched/truncated IDs are plain text; absent actor fields are not zero or invented links',()=>{
 const f=fixture();f.actions[0].proposal.basis_evidence_ids=['ABSENT','TEST-NOTE-RED_0','test-note-Red_1'];Reflect.deleteProperty(f,'decisions');Reflect.deleteProperty(f.private_views.Red_0,'research_evidence');
 render(<Harness frame={f} view="Red_0"/>);
 expect(screen.queryByRole('button',{name:/^Open evidence/})).toBeNull();expect(screen.queryByRole('button',{name:/^Open decisions/})).toBeNull();expect(screen.getByText('Decisions: Not recorded in this view')).toBeTruthy();
 expect(document.body.textContent).toContain('ABSENT · no exact match in the loaded step and lens');expect(document.body.textContent).not.toContain(PEER_EVIDENCE);
 expect(screen.queryByRole('button',{name:/^Open available evidence/})).toBeNull();
});

test('routine rerenders do not steal focus; context changes clear highlights and obsolete callbacks cannot navigate or clear a fresh target',()=>{
 const f=fixture();let nav!:ReturnType<typeof useInvestigationNavigation>;const capture=(n:typeof nav)=>{nav=n;};
 const app=render(<Harness frame={f} capture={capture}/>);click(/^Open actions for Red_0/);const oldNavigate=nav.navigate,oldClear=nav.clear;const oldTarget=actorTarget(f,'truth','Red_0','research')!;
 const outside=screen.getByRole('button',{name:'Unrelated keyboard destination'});outside.focus();app.rerender(<Harness frame={f} capture={capture}/>);expect(document.activeElement).toBe(outside);
 app.rerender(<Harness frame={f} view="Red_0" capture={capture}/>);expect(targets()).toHaveLength(0);act(()=>oldNavigate(oldTarget));expect(targets()).toHaveLength(0);
 click(/^Open actions for Red_0/);expect(targets()).toHaveLength(1);act(()=>oldClear());expect(targets()).toHaveLength(1);
 for(const change of [{selection:null},{selection:'Red_1'},{run:'B'},{revision:'requested-tick-2'},{frame:null},{frame:{...f,tick:2}}]){
   app.rerender(<Harness frame={f} capture={capture}/>);click(/^Open actions for Red_0/);app.rerender(<Harness frame={f} {...change} capture={capture}/>);expect(targets()).toHaveLength(0);expect(screen.queryByRole('status')).toBeNull();
 }
 app.unmount();act(()=>oldNavigate(oldTarget));expect(document.querySelectorAll('[data-record-highlight]')).toHaveLength(0);
});

test('manual tab keyboard exploration clears jump state; tab target has visible textual explanation without delayed focus work',()=>{
 const f=fixture();render(<Harness frame={f}/>);click(/^Open available evidence for Red_0/);
 expect(screen.getByRole('tab',{name:'Evidence'}).tabIndex).toBe(0);expect(targets().length).toBe(2);
 const tab=screen.getByRole('tab',{name:'Evidence'});tab.focus();fireEvent.keyDown(tab,{key:'ArrowRight'});expect(document.activeElement).toBe(screen.getByRole('tab',{name:'Timeline'}));expect(targets()).toHaveLength(0);fireEvent.keyDown(document.activeElement!,{key:'Enter'});expect(screen.getByRole('tab',{name:'Timeline'}).getAttribute('aria-selected')).toBe('true');
});
