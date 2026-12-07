import {useEffect} from 'react';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {afterEach,expect,test,vi} from 'vitest';
import WorkbenchLayout from '../src/laboratory/WorkbenchLayout';
afterEach(cleanup);
test('the map subtree survives case-file tab/record changes and resize, preserving its local camera state',()=>{
 const mounted=vi.fn(),disposed=vi.fn();
 function Map(){useEffect(()=>{mounted();return disposed;},[]);return <input aria-label="Retained camera sentinel" defaultValue="pan=37,zoom=1.4"/>;}
 const view=(label:string)=><WorkbenchLayout graph={<Map/>} inspector={<aside aria-label="Node inspector">Worker 0</aside>} investigation={<section aria-label="Investigation records">{label}</section>}/>;
 const app=render(view('Actions & decisions'));const graph=screen.getByRole('textbox',{name:'Retained camera sentinel'});
 fireEvent.change(graph,{target:{value:'pan=51,zoom=1.9'}});
 for(const tab of ['Messages','Evidence: duplicate matches','Timeline']) {app.rerender(view(tab));window.dispatchEvent(new Event('resize'));expect(screen.getByRole('textbox',{name:'Retained camera sentinel'})).toBe(graph);expect((graph as HTMLInputElement).value).toBe('pan=51,zoom=1.9');}
 expect(mounted).toHaveBeenCalledTimes(1);expect(disposed).not.toHaveBeenCalled();
 const map=document.querySelector('.workbench-map')!,casefile=document.querySelector('.workbench-casefile')!;
 expect(map.compareDocumentPosition(casefile)&Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();expect(casefile.contains(screen.getByLabelText('Node inspector'))).toBe(true);
 app.unmount();expect(disposed).toHaveBeenCalledTimes(1);
});
