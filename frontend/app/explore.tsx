import {useEffect, useRef, useState} from "react";
import {ArrowLeft, ArrowRight, ArrowUpRight, BriefcaseBusiness, Compass, MapPin, Pause, Play, X} from "lucide-react";
import photos from "./photos.json";

const places = [
  {city:"Srinagar", region:"Jammu & Kashmir", name:"Dal Lake", interest:"Outdoors", duration:"1 hr 15 min", description:"Take a lakeside walk past houseboats with mountain views across the water."},
  {city:"Kochi", region:"Kerala", name:"Chinese fishing nets", interest:"Outdoors", duration:"1 hr", description:"Walk along the Fort Kochi waterfront and watch the silhouettes of the fishing nets against the evening sky."},
  {city:"Kolkata", region:"West Bengal", name:"Howrah Bridge", interest:"Heritage", duration:"45 min", description:"See the steel span of Howrah Bridge from the banks of the Hooghly River."},
  {city:"Jaipur", region:"Rajasthan", name:"Hawa Mahal", interest:"Heritage", duration:"1 hr 15 min", description:"See the Pink City through the intricate lattice windows of the Palace of Winds."}
];
const wrap = (n:number)=>(n+places.length)%places.length;

export function Explore({count, choose, busy}:{count:number; choose:(city:string,interest:string)=>void; busy:boolean}){
  const [slide, setSlide] = useState(0);
  const [paused,setPaused] = useState(true);
  const [preview,setPreview] = useState<number|null>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(()=>setPaused(window.matchMedia("(prefers-reduced-motion: reduce)").matches),[]);
  useEffect(()=>{
    if(paused || preview!==null) return;
    const timer = setInterval(()=>{if(!document.querySelector("dialog[open]")) setSlide(n=>wrap(n+1))},9000);
    return ()=>clearInterval(timer);
  },[paused,preview]);
  const place = places[slide];
  const selected = places[preview??slide];
  function inspect(index:number){
    setPreview(index);
    dialog.current?.showModal();
  }
  function move(direction:number){
    if(preview!==null) setPreview(wrap(preview+direction));
    else {setPaused(true);setSlide(wrap(slide+direction));}
  }
  const arrows = <>
    <button aria-label="Previous place" onClick={()=>move(-1)}><ArrowLeft/></button>
    <button aria-label="Next place" onClick={()=>move(1)}><ArrowRight/></button>
  </>;
  return <>
    <section className="hero" aria-label="Featured destinations">
      {photos.map((photo,i)=><img className={slide===i?"scene active":"scene"} key={photo.image} src={photo.image} alt="" fetchPriority={i===0?"high":"low"}/>)}
      <header className="wrap">
        <a className="brand" href="/"><Compass/>Waymark</a>
        <nav><a href="#discover">Explore</a><button disabled={busy} onClick={()=>choose("","Heritage")}>Plan worldwide</button></nav>
        <a className="saved" href="#plans"><BriefcaseBusiness size={18}/>My trips ({count})</a>
      </header>
      <div className="wrap spotlight">
        <div className="intro" key={slide}>
          <div className="script">Discover</div>
          <h1>{place.city}</h1>
          <button className="location" onClick={()=>inspect(slide)}><MapPin size={19}/>{place.name}, {place.region} <ArrowUpRight size={17}/></button>
          <button className="primary" disabled={busy} onClick={()=>choose(place.city,place.interest)}>Plan my trip <ArrowRight size={20}/></button>
        </div>
        <div className="reel">
          {[2,1].map(offset=>{
            const index=wrap(slide+offset);
            return <button key={index} onClick={()=>inspect(index)}><img src={photos[index].image} alt=""/><span>{places[index].city}</span></button>
          })}
        </div>
      </div>
      <div className="wrap controls">{arrows}<strong>0{slide+1}</strong><div className="track"><i style={{width:(slide+1)*25+"%"}}/></div>04
        <button className="pause" aria-label={paused?"Play slideshow":"Pause slideshow"} onClick={()=>setPaused(!paused)}>{paused?<Play size={15}/>:<Pause size={15}/>}</button>
      </div>
    </section>
    <dialog ref={dialog} aria-labelledby="place-title" onClose={()=>setPreview(null)} onClick={e=>{if(e.target===dialog.current)dialog.current.close()}}>
      <div className="photo"><img src={photos[preview??slide].image} alt={selected.name}/><button className="close" onClick={()=>dialog.current?.close()} aria-label="Close preview"><X/></button><div className="controls">{arrows}</div></div>
      <article><small>{selected.city} · {selected.interest}</small><h2 id="place-title">{selected.name}</h2>
      <p>{selected.description}</p><p>Suggested visit · {selected.duration}</p>
      <button disabled={busy} className="primary" onClick={()=>{dialog.current?.close();choose(selected.city,selected.interest)}}>Plan a new {selected.city} trip <ArrowRight size={19}/></button></article>
    </dialog>
    <section className="wrap discover" id="discover">
      <button className="primary world" disabled={busy} onClick={()=>choose("","Heritage")}>Search worldwide <ArrowUpRight size={18}/></button><small>Four corners of India</small><h2>Where to <em>next?</em></h2>
      <div className="gallery">{places.map((p,i)=><button key={p.name} onClick={()=>inspect(i)}><img src={photos[i].image} alt=""/><span><b>{p.name}<ArrowUpRight size={18}/></b>{p.city} · {p.duration}</span></button>)}</div>
    </section>
  </>;
}

export function Credits(){
  return <footer className="wrap"><details><summary>Photo credits</summary>
    <p>City search by <a href="https://open-meteo.com/">Open-Meteo</a>. Nearby sights adapted from <a href="https://www.geonames.org/">GeoNames</a> under <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a>.</p>
    <p>Wikimedia Commons photographs, resized and converted to WebP. Display crops vary by screen.</p>
    {photos.map((p,i)=><p key={p.image}><a href={p.source}>{places[i].name}</a> by {p.credit} · <a href={"https://creativecommons.org/licenses/by-sa/"+p.license+"/"}>CC BY-SA {p.license}</a></p>)}
  </details></footer>
}
