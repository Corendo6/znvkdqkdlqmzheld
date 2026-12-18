import React, { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { MoreHorizontal } from 'lucide-react';

export function InventoryRowActions({onPending,onInbound,onMargin,onDetails}:{onPending:()=>void;onInbound:()=>void;onMargin:()=>void;onDetails:()=>void}) {
    const [position,setPosition]=useState<{left:number;top:number}|null>(null);
    const trigger=useRef<HTMLButtonElement>(null), menu=useRef<HTMLDivElement>(null);
    useEffect(()=>{
        if(!position)return;
        menu.current?.querySelector('button')?.focus();
        const close=(e:PointerEvent)=>{if(!menu.current?.contains(e.target as Node)&&!trigger.current?.contains(e.target as Node))setPosition(null);};
        const key=(e:KeyboardEvent)=>{if(e.key==='Escape'){e.stopPropagation();setPosition(null);trigger.current?.focus();}};
        const dismiss=()=>setPosition(null);
        document.addEventListener('pointerdown',close);document.addEventListener('keydown',key,true);
        window.addEventListener('resize',dismiss);window.addEventListener('scroll',dismiss,true);
        return()=>{document.removeEventListener('pointerdown',close);document.removeEventListener('keydown',key,true);window.removeEventListener('resize',dismiss);window.removeEventListener('scroll',dismiss,true);};
    },[position]);
    function select(action:()=>void){setPosition(null);action();}
    return <div className="inventory-row-actions"><button type="button" onClick={onPending}>입고중 입력</button><button type="button" ref={trigger} aria-label="더보기" aria-expanded={!!position} onClick={()=>{const b=trigger.current!.getBoundingClientRect();setPosition(position?null:{left:Math.max(8,Math.min(b.right-160,window.innerWidth-168)),top:Math.max(8,Math.min(b.bottom+4,window.innerHeight-145))});}}><MoreHorizontal size={18}/></button>{position&&createPortal(<div ref={menu} className="inventory-actions-menu" role="group" aria-label="재고 행 추가 작업" style={position}><button onClick={()=>select(onInbound)}>입고 관리</button><button onClick={()=>select(onMargin)}>마진 수정</button><button onClick={()=>select(onDetails)}>상세</button></div>,document.body)}</div>;
}
