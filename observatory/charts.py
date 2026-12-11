from html import escape


def trend_svg(points,unit):
    if not points:return '<p class="empty">No published observations for this selection.</p>'
    values=[p['average'] for p in points];low=min(values)*.9;high=max(values)*1.1
    if high<=low:high=low+1
    width,height=960,240
    coords=[(60+i*(840/max(1,len(points)-1)),195-(value-low)/(high-low)*155) for i,value in enumerate(values)]
    path=' '.join(('M' if i==0 else 'L')+f'{x:.2f},{y:.2f}' for i,(x,y) in enumerate(coords))
    grid=''.join(f'<line x1="60" y1="{40+i*38}" x2="920" y2="{40+i*38}" stroke="#e6e8ed"/>' for i in range(5))
    dots=''.join(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="5" fill="#da744c"/><text x="{x:.2f}" y="{y-13:.2f}" text-anchor="middle" font-size="13" fill="#294356">₱{points[i]["average"]:.2f}</text><text x="{x:.2f}" y="225" text-anchor="middle" font-size="12" fill="#6e7c88">{escape(points[i]["week"][5:])}</text>' for i,(x,y) in enumerate(coords))
    return f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Published weekly average prices in PHP per {escape(unit)}"><title>Weekly published average, PHP per {escape(unit)}</title>{grid}<path d="{path}" fill="none" stroke="#da744c" stroke-width="3"/>{dots}</svg>'
