"""Bound sub-centimetre bevel tessellation in temporary browser derivatives.

These named batches were profiled and inspected at production camera distances.
Every authored brick, hole, frame and width remains. Native data and modifier
settings on disk are never changed; the caller restores temporary settings.
"""
OLD_EDGE_BATCHES = frozenset({
    'OLD194_STONE_OLD_V112_retained_Secondary_stone_facades',
    'OLD_V112_retained_D5_windows85_retained_Window_sash_bars',
    'OLD_V112_retained_Window_sash_frames',
    'OLD194_STONE_OLD_V112_retained_Window_stone_reveals',
    'OLD194_STONE_OLD_V112_retained_Window_stone_lintels',
    'OLD194_STONE_OLD_V112_retained_Window_stone_sills',
})
SAW_BRICK_BATCHES = frozenset(f'SAW_NEXT_SCREEN_flush_{index}' for index in range(9))


def reviewed_bevel_source(obj, objects_by_name, expected_sources):
    """Resolve a reviewed batch through retained source objects and aliases."""
    visited = set()
    while obj is not None and obj.name not in visited:
        visited.add(obj.name)
        if obj.name in expected_sources:
            return obj.name
        alias = obj.get('webGeometrySource')
        if alias in expected_sources:
            return alias
        obj = objects_by_name.get(obj.get('originalObject'))
    return None


def budget_web_bevels(objects):
    """Apply a checked one-segment chamfer only to the reviewed edge batches."""
    states = []
    seen_sources = set()
    expected_sources = OLD_EDGE_BATCHES | SAW_BRICK_BATCHES
    objects_by_name = {obj.name: obj for obj in objects}
    for obj in objects_by_name.values():
        if obj.hide_render:
            continue
        # Replacement editions inherit the source policy instead of changing
        # tessellation merely because the editable object has a new name.
        source = reviewed_bevel_source(obj, objects_by_name, expected_sources)
        width = .018 if source in OLD_EDGE_BATCHES else .003 if source in SAW_BRICK_BATCHES else None
        if width is None:
            continue
        assert source not in seen_sources, 'Duplicate reviewed bevel source: ' + source
        seen_sources.add(source)
        bevels = [m for m in obj.modifiers if m.type == 'BEVEL']
        assert len(bevels) == 1, 'Reviewed bevel identity changed: ' + obj.name
        bevel = bevels[0]
        assert bevel.segments == 2 and abs(bevel.width - width) < 1e-7, obj.name
        states.append((bevel, bevel.segments))
        bevel.segments = 1
    assert seen_sources == expected_sources, 'Reviewed bevel sources changed: ' + str(seen_sources ^ expected_sources)
    return states


def restore_web_bevels(states):
    for modifier, segments in states:
        modifier.segments = segments
