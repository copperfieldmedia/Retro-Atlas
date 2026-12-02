def patch_oot_3d_for_site(html):
    """Apply checksum-safe corrections to the verified Ocarina 3D world atlas.

    Run only *after* the source release passed size and SHA-256 validation.
    Preserve ROM-derived actors, exact marker anchors, terrain assets and music.
    """
    def replace(old, new, n=1):
        nonlocal html
        old, new = old.encode(), new.encode()
        if html.count(old) != n:
            raise ValueError('OoT verified atlas version changed near ' + repr(old[:75]))
        html = html.replace(old, new)

    replace('Put your sword away if necessary, face the crawlspace and use the action prompt to crawl through. Beyond it, let the rolling boulder pass and follow behind it rather than trying to squeeze past its front.',
            'Face the crawlspace and press the action button to crawl through. You have no sword yet, so avoid the rolling boulder: let it pass and follow behind it instead of trying to squeeze past its front.', 2)
    replace("You can now explore the adult half. Use the Longshot, Lens of Truth and Mirror Shield to turn the temple's obstacles into paths.",
            'You can now explore the adult half. Use the Longshot and Lens of Truth for the early obstacles. The Mirror Shield comes later in this temple; collect it before attempting the sunlight puzzles.', 2)

    # The independent item checklist must never remove items from the atlas.
    replace('Ye.setItems(Dc())', 'Ye.setItems(De.items)', 2)
    replace('d.setItems(Dc())', 'd.setItems(De.items)')

    replace('this.showPins=!0,this.showLabels=!0,',
            'this.showPins=!0,this.showAllPins=!0,this.markerFilter="all",this.showLabels=!0,')
    replace('<label><input type="checkbox" data-world-toggle="showPins" checked>Markers</label>',
            '<label><input type="checkbox" data-world-toggle="showPins" checked>Markers</label><label><input type="checkbox" data-world-toggle="showAllPins" checked>All zoom levels</label><label>Find <select data-world-marker-filter aria-label="Filter 3D world map waypoints"><option value="all">All discoveries</option><option value="skulltula">Gold Skulltulas</option><option value="heart-piece">Heart Pieces</option><option value="song">Songs</option><option value="other">Other items</option></select></label>')
    replace('this.listen(this.root,"change",t=>{let a=t.target.dataset.worldToggle;',
            'this.listen(this.root,"change",t=>{if(t.target.dataset.worldMarkerFilter){this.markerFilter=t.target.value,this.setItems(this.items);return}let a=t.target.dataset.worldToggle;')
    replace('eligibleItem(e){let t=tr.markers[e.id]?.anchors||[];',
            'visibleItemKind(e){return this.markerFilter==="all"||this.markerFilter==="skulltula"&&e.kind==="skulltula"||this.markerFilter==="heart-piece"&&["heart-piece","heart-container"].includes(e.kind)||this.markerFilter==="song"&&e.kind==="song"||this.markerFilter==="other"&&!([ "skulltula","heart-piece","heart-container","song"].includes(e.kind))}eligibleItem(e){let t=tr.markers[e.id]?.anchors||[];')
    replace('for(let a of this.items)for(let i of tr.markers[a.id]?.anchors||[])',
            'for(let a of this.items.filter(a=>this.visibleItemKind(a)))for(let i of tr.markers[a.id]?.anchors||[])')
    replace('let c={members:a,component:n,button:s,label:d,point:ar(er(n,r.position))};',
            'let c={members:a,displayMembers:a,component:n,button:s,label:d,point:ar(er(n,r.position))};')
    replace('this.listen(s,"click",()=>{a.length>1?this.openMarkerMenu(c):this.onSelect({...i,atlasAnchor:r})})',
            'this.listen(s,"click",()=>{(c.displayMembers||c.members).length>1?this.openMarkerMenu(c):this.onSelect({...i,atlasAnchor:r})})')
    replace('for(let{item:r,anchor:n}of e.members){let s=document.createElement("button");s.type="button",s.textContent=r.name',
            'for(let{item:r,anchor:n}of e.displayMembers||e.members){let s=document.createElement("button");s.type="button",s.textContent=r.name')
    replace('a.textContent="At this same location",t.append(a);for(let{item:r,anchor:n}of e.displayMembers||e.members)',
            'a.textContent="Grouped nearby waypoints · zoom for exact positions",t.append(a);for(let{item:r,anchor:n}of e.displayMembers||e.members)')
    replace('for(let t of["showPins","showLabels","showConnections","showWarps"]',
            'for(let t of["showPins","showAllPins","showLabels","showConnections","showWarps"]')

    # These substitutions target the assembled 3D world only, not dungeon rooms.
    begin = html.index(b'drawOverlay(){let e=this.viewport.clientWidth,t=this.viewport.clientHeight')
    end = html.index(b'invalidate(){this.dead||!this.loaded', begin)
    overlay = html[begin:end]
    if overlay.count(b's.get(g.id)>240') != 1 or overlay.count(b's.get(u.component.id)>240') != 1:
        raise ValueError('Original world marker visibility changed')
    overlay = overlay.replace(b's.get(g.id)>240', b'(this.showAllPins||s.get(g.id)>240)')
    overlay = overlay.replace(b's.get(u.component.id)>240', b'(this.showAllPins||s.get(u.component.id)>240)')
    if overlay.count(b'this.svg.innerHTML=a.join("");') != 1:
        raise ValueError('Original world overlay render changed')

    # Cluster ONLY in the 2D button overlay. Never modify source coordinates.
    # Each grouped menu links back to its exact ROM actor anchor.
    grouping = '''for(const rec of this.pins)rec.displayMembers=rec.members;
    const clusters=[];
    for(const rec of this.pins){
      if(rec.button.hidden)continue;
      const pixel=this.project(rec.point);
      const c=clusters.find(group=>group.area===rec.component.id&&Math.hypot(group.pixel.x-pixel.x,group.pixel.y-pixel.y)<34);
      if(c)c.records.push(rec);
      else clusters.push({area:rec.component.id,pixel,records:[rec]});
    }
    for(const c of clusters){
      const lead=c.records[0],unique=new Map();
      for(const r of c.records)for(const member of r.members)unique.set(member.item.id,member);
      lead.displayMembers=[...unique.values()];
      for(const r of c.records.slice(1))r.button.hidden=true;
      const count=lead.displayMembers.length;
      let badge=lead.button.querySelector('.rom-pin-count');
      if(!badge){badge=document.createElement('span');badge.className='rom-pin-count';lead.button.append(badge)}
      badge.hidden=count<2;badge.textContent=String(count);
      lead.label.textContent=count>1?count+' nearby waypoints':lead.displayMembers[0].item.name;
      lead.button.title=lead.displayMembers.map(x=>x.item.name).join(' · ');
      lead.button.setAttribute('aria-label',lead.button.title);
      lead.button.classList.toggle('done',lead.displayMembers.every(x=>this.completed?.has(x.item.id)));
      lead.button.classList.toggle('selected',lead.displayMembers.some(x=>x.item.id===this.objective));
    }
    if(this.markerMenu&&this.markerMenu.record.button.hidden)this.closeMarkerMenu();
    '''
    overlay = overlay.replace(b'this.svg.innerHTML=a.join("");', grouping.encode()+b'this.svg.innerHTML=a.join("");')
    html = html[:begin] + overlay + html[end:]
    return html
