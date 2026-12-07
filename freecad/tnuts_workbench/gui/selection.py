"""3D view selection observer for picking base objects, back faces, and recesses."""

from __future__ import annotations

from typing import Any, Callable

import FreeCAD

from freecad.tnuts_workbench.core.utils import to_vector


class BackFaceSelectionObserver:
    """Observer to intercept user clicks in the 3D view on shapes, faces, or meshes."""

    def __init__(
        self,
        callback: Callable[[Any, Any, str, FreeCAD.Vector | None], None],
    ) -> None:
        self.callback = callback
        self.enabled = True

    def addSelection(
        self, doc_name: str, obj_name: str, sub_name: str, pnt: Any
    ) -> None:
        if not self.enabled:
            return
        doc = FreeCAD.getDocument(doc_name)
        obj = doc.getObject(obj_name) if doc else None
        if obj:
            pt = to_vector(pnt)
            self.callback(doc, obj, sub_name, pt)
