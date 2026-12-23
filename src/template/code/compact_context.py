"""Keep dense contrast maps for local scoring; give the LLM a compact summary."""
def compact(data):
    grid=data['detail_map'];rows=len(grid);cols=len(grid[0]);density=[]
    for r in range(6):
        row=[]
        for c in range(6):
            cells=[grid[y][x] for y in range(r*rows//6,(r+1)*rows//6) for x in range(c*cols//6,(c+1)*cols//6)]
            row.append(round(100*sum(cells)/len(cells)))
        density.append(row)
    return dict(canvas=data['canvas'],blocks=[dict(id=b['id'],role=b['role'],words=b['words']) for b in data['blocks']],
        font_ranges_px=data['font_ranges_px'],protected_regions=[],
        detail_map_6x6_percent=density,detail_map_meaning='6 rows top to bottom; 6 columns left to right. High contrast-detail density is a soft preference against covering subjects, NOT a forbidden region.',
        overlay_instructions=data['overlay_instructions'],
        measured_sizes=[dict(id=m['id'],width_height_font_px=[[s['width_px'],s['height_px'],s['font_px']] for s in m['examples']]) for m in data['measured_sizes']],
        retrieved_examples=[dict(id=e['id'],aspect=e['aspect'],geometry=[[b['role'],*[round(v,3) for v in b['box']]] for b in e['output_geometry'][:8]]) for e in data['retrieved_examples']],
        note='Source example boxes are approximate normalized geometry. Measurement rows are exact font sizes and widths/heights in pixels. No output copy; return block ids and geometry only.')
