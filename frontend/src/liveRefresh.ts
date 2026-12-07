/** Keep saved views current after changes made from another page or tab. */
export function watchRefresh<T>(read:()=>Promise<T>, apply:(value:T)=>void, fail:(error:unknown)=>void,
  options:{interval?:number;target?:EventTarget;surface?:(EventTarget&{visibilityState?:string})}={}) {
  const target=options.target??window;
  const surface=options.surface??document;
  let stopped=false, busy=false, again=false;
  let timer:ReturnType<typeof setTimeout>|undefined;
  async function refresh() {
    if(stopped)return;
    if(busy){again=true;return;}
    clearTimeout(timer);busy=true;
    try {const value=await read();if(!stopped)apply(value);}
    catch(error){if(!stopped)fail(error);}
    finally {
      busy=false;
      if(!stopped){if(again){again=false;void refresh();}else timer=setTimeout(refresh,options.interval??1500);}
    }
  }
  const focus=()=>{void refresh();};
  const visible=()=>{if(surface.visibilityState!=='hidden')void refresh();};
  target.addEventListener('focus',focus);surface.addEventListener('visibilitychange',visible);
  void refresh();
  return ()=>{stopped=true;clearTimeout(timer);target.removeEventListener('focus',focus);surface.removeEventListener('visibilitychange',visible);};
}
