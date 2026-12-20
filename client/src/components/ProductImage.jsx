import { useId, useState } from 'react';
import { Package } from 'lucide-react';
import { extractMedia } from '../productDisplay';

const finishes = {
  Indigo: ['#b2cbff','#5b68df','#15194a'], Graphite: ['#73777c','#31343b','#131419'],
  Sage: ['#c9deb9','#829c87','#344c46'], Violet: ['#e5d5fe','#9a80c3','#433464'],
  Coral: ['#ffdfb0','#f18469','#932f52'], Sand: ['#f6ede0','#c8b9a8','#695e54'],
  Blue: ['#b0ebf8','#448bc1','#142c54'],
};

export function ProductImage({ product }) {
  const id = useId();
  const [failed, setFailed] = useState(false);
  const { imageUrl } = extractMedia(product.specs);
  const category = product.category?.toLowerCase();
  if (imageUrl && !failed) return <img alt="" loading="lazy" src={imageUrl} referrerPolicy="no-referrer" onError={() => setFailed(true)} />;
  if (!['phone', 'headphone', 'laptop'].includes(category)) return <Package size={42} color="#7e8998" aria-hidden />;
  const [light, mid, dark] = finishes[product.specs?.finish] || finishes[category === 'headphone' ? 'Graphite' : 'Indigo'];
  const fill = key => 'url(#' + id + key + ')';
  return <svg viewBox="0 0 240 160" className="device" aria-hidden="true">
    <defs>
      <linearGradient id={id+'shell'} x2=".8" y2="1">
        <stop stopColor={light}/><stop offset=".38" stopColor={mid}/><stop offset="1" stopColor={dark}/>
      </linearGradient>
      <linearGradient id={id+'edge'}>
        {['#515359','#d3d5db','#92959d','#e8e9ed','#6f737b'].map((c,i)=><stop key={c} offset={i/4} stopColor={c}/>)}
      </linearGradient>
      <linearGradient id={id+'wave'} x1="0" y1=".8" x2="1" y2=".2">
        <stop stopColor={dark}/><stop offset=".5" stopColor={mid}/><stop offset="1" stopColor={light}/>
      </linearGradient>
      <radialGradient id={id+'shadow'}><stop stopColor="#14172b" stopOpacity=".34"/><stop offset="1" stopColor="#182136" stopOpacity="0"/></radialGradient>
      <radialGradient id={id+'pad'} cx=".36" cy=".28" r=".75"><stop stopColor={light}/><stop offset=".65" stopColor={mid}/><stop offset="1" stopColor={dark}/></radialGradient>
      <clipPath id={id+'screen'}><rect x="44" y="28" width="152" height="94" rx="3"/></clipPath>
    </defs>
    <ellipse cx="120" cy="143" rx={category==='laptop'?119:77} ry="9" fill={fill('shadow')}/>
    {category === 'laptop' && <>
      <rect x="39" y="23" width="162" height="104" rx="6" fill="#171921" stroke="#6c7079" strokeWidth="1.5"/>
      <g clipPath={fill('screen')}>
        <rect x="44" y="28" width="152" height="94" fill={fill('shell')}/>
        {Array.from({length:7},(_,i)=><path key={i} transform={`translate(${i*8} ${i*5})`} d="M-55 100C55 30 45 198 150 33S210 165 282 22V156H-55Z" fill={fill('wave')} stroke={light} strokeWidth=".5"/>)}
      </g>
      <circle cx="120" cy="26" r="1" fill="#49505d"/>
      <path d="M39 126H201L226 137H14Z" fill="#b3b6be"/>
      <path d="M48 127H192L205 133H35Z" fill="#656874"/>
      <path d="M14 137H226Q224 142 214 142H26Q16 142 14 137" fill={fill('edge')}/>
      <path d="M101 137H139L136 139H104Z" fill="#787c84"/>
    </>}
    {category === 'phone' && <>
      <g transform="rotate(-10 98 83)">
        <rect x="64" y="16" width="64" height="125" rx="12" fill={dark}/>
        <rect x="66" y="16" width="62" height="123" rx="12" fill={fill('shell')} stroke={light}/>
        {[31,50,69].map(y=><g key={y}><circle cx="80" cy={y} r="9" stroke={dark} fill={light}/>
          <circle cx="80" cy={y} r="7.5" fill="#151821"/><circle cx="80" cy={y} r="4" fill="#2b3240"/><circle cx="82" cy={y-2} r="1.3" fill="#919bb0"/></g>)}
        <circle cx="97" cy="41" r="3" fill="#fcf6de"/>
      </g>
      <g transform="rotate(8 143 84)">
        <rect x="111" y="15" width="64" height="127" rx="12" fill="#13161a" stroke={dark} strokeWidth="2"/>
        <rect x="114" y="18" width="58" height="121" rx="9" fill={fill('wave')}/>
        {[0,1,2].map(i=><ellipse key={i} cx="143" cy={55+i*23} rx="28" ry="35" fill={fill('shell')} stroke={light} strokeWidth=".5"/>)}
        <circle cx="143" cy="23" r="2.4" fill="#14151e"/>
      </g>
    </>}
    {category === 'headphone' && <g transform="rotate(-14 120 82)">
      <path d="M68 101C41 -6 199 -6 172 101" fill="none" stroke={dark} strokeWidth="10"/>
      <path d="M67 95C44 -6 196 -6 173 95" fill="none" stroke={fill('shell')} strokeWidth="8"/>
      <path d="M67 61C79 3 161 3 173 61" fill="none" stroke={mid} strokeWidth="14" strokeLinecap="round"/>
      <path d="M68 55C83 3 157 3 172 55" fill="none" stroke={light} opacity=".65" strokeWidth="2"/>
      {[0,1].map(i=><g key={i} transform={i?'translate(240) scale(-1 1)':''}>
        <g transform="rotate(-21 81 108)">
          <rect x="72" y="78" width="30" height="65" rx="14" fill={fill('pad')} stroke={dark}/>
          <rect x="53" y="79" width="27" height="62" rx="13" fill={fill('shell')} stroke={dark}/>
          <ellipse cx="65" cy="110" rx="13" ry="27" fill={fill('pad')}/>
          <path d="M62 84V69" stroke={dark} strokeWidth="8" strokeLinecap="round"/>
        </g>
      </g>)}
    </g>}
  </svg>;
}
