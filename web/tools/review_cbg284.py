"""Export complete CBG private before/after views through the production exporter.

Includes render-eligible exterior and public structure. No isolated roof view,
Blender beauty render, full-campus save, public asset or metadata write.
"""

import ast
import json
import sys
from pathlib import Path

import bpy

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web/tools"))
from integrate_exterior_round194 import update_scene
from refine_cbg284 import BASE, NEW, OUT, SHA, SOURCE, load_component, sha, write


def main():
    audit = json.loads((OUT / "audit.json").read_text())
    fresh = json.loads((OUT / "fresh-process-verification.json").read_text())
    assert sha(BASE) == SHA and fresh["status"] == "passed-bounded-candidate"
    assert (
        sha(ROOT / audit["componentPath"])
        == fresh["componentSha256"]
        == audit["componentSha256"]
    )
    exporter = ROOT / "web/tools/export_scene.py"
    syntax = ast.parse(exporter.read_text())
    functions = [
        node
        for node in syntax.body
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef))
    ]
    records = json.loads((ROOT / "web/tools/building-metadata.json").read_text())[
        "buildings"
    ]
    record = next(r for r in records if r["code"] == "CBG")
    outputs = {}
    contexts = {}
    for phase in ["before", "after"]:
        bpy.ops.wm.open_mainfile(filepath=str(BASE))
        update_scene()
        if phase == "after":
            load_component(audit)
        namespace = {
            "__file__": str(exporter),
            "ROOT": ROOT,
            "OUTPUT": OUT,
            "full_detail": True,
            "material_cache": {},
            "depsgraph": bpy.context.evaluated_depsgraph_get(),
            "records": records,
        }
        # Reuse only fixed repository export definitions, excluding top-level writes.
        exec(  # noqa: S102
            compile(
                ast.Module(body=functions, type_ignores=[]),
                "cbg284-private-export",
                "exec",
            ),
            namespace,
        )
        objects = namespace["exterior_objects"](record)
        eligible = set(bpy.data.scenes["00_CAMPUS_COMPLETE"].objects)
        objects = [o for o in objects if o in eligible and not o.hide_render]
        # Match the production detail modifier policy for the same source names.
        for obj in objects:
            name = namespace["source_geometry_name"](obj)
            for modifier in obj.modifiers:
                if modifier.type == "BEVEL" and not name.startswith(("CBG_NEXT_",)):
                    modifier.show_viewport = False
                    modifier.show_render = False
        update_scene()
        namespace["depsgraph"] = bpy.context.evaluated_depsgraph_get()
        scene = bpy.data.scenes.new("CBG284_PRIVATE_" + phase)
        namespace["clone_group"](objects, "CBG", scene)
        namespace["export_scene"](scene, phase + ".glb")
        contexts[phase] = sorted(o.name for o in objects)
        outputs[phase] = {
            "path": str((OUT / (phase + ".glb")).relative_to(ROOT)),
            "sha256": sha(OUT / (phase + ".glb")),
            "bytes": (OUT / (phase + ".glb")).stat().st_size,
        }
    assert set(contexts["before"]) - {SOURCE} == set(contexts["after"]) - {NEW}
    assert "CBG223_ground_with_registered_LG_opening" in contexts["before"]
    assert sha(BASE) == SHA
    write(
        OUT / "private-export.json",
        {
            "baselineSha256": SHA,
            "componentSha256": audit["componentSha256"],
            "outputs": outputs,
            "completeCBGContext": contexts,
            "publicRoofIncluded": True,
            "renderer": "unchanged production CampusViewer",
            "exporterSha256": sha(exporter),
            "privateExporterSha256": sha(Path(__file__)),
            "publicAssetsOrMetadataModified": False,
            "nativeSaved": False,
        },
    )
    print("CBG284_PRIVATE_EXPORT_READY", flush=True)


if __name__ == "__main__":
    main()
