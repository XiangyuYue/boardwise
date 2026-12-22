"""Controlled **write** transport for the official LCEDA Pro command-line client.

This is an API layer, not a command surface.  It does not register a CLI verb, it
does not open or select a session, and it does not choose a page: the caller names
one executable, one session id and the expected project/page UUIDs, and every
page-scoped write refuses to run until the host's own identity read matches those
UUIDs verbatim.

The layout is still produced elsewhere.  This module consumes the existing
``ChangePlan`` (the ``draw-module`` plan ``engines.drawapply.module_plan`` builds),
reads its ``draw_parts`` / ``draw_wires`` / ``draw_flags`` rows, and turns each row
into one closed JavaScript snippet.  No second layout schema, no routing decision
and no netlist judgement lives here: after the parts are placed the only thing
this module decides is the acceptance it was asked for — every planned pin is read
back through ``sch.component_pins`` and compared with ``part + offset`` within half
a grid; a disagreement stops the run *before* the first wire.

Safety shape (deliberately the same discipline as ``lceda_cli``):

* ``action`` is a name in a closed map.  Anything else raises
  :class:`LcedaApplyNotImplemented` before a process exists.  There is no fallback
  to the bridge and there is no caller-supplied JavaScript.
* every action's source is a fixed template; the only caller data that reaches it
  is one ``json.dumps`` literal (and two expected-UUID literals).  The snippet for
  a write body reads the project/page identity first and returns a structured
  ``refusal`` instead of writing when either UUID differs.
* a write that times out or whose transport dies is reported as ``unknown`` —
  never as "nothing was written" — and is not retried.  ``wrote`` is ``None`` in
  that case, ``False`` only where the host answered before the write started.
* saving is opt-in.  ``execute_plan(..., save=False)`` is the default and then
  ``sch.doc.save`` is never called.
* the official geometry read answers ten ``sections``; :func:`_verify_baseline`
  projects them onto the flat dump ``sch.geometry`` promises and hands that to
  ``drawapply.guard_problems``, so a declared baseline is compared by the same
  census a bridge plan uses.  A section that is missing, unavailable, carries a
  read error, a non-list payload, a missing/duplicate primitive id or another
  page is ``UNVERIFIED_BASELINE`` with zero writes.  This module does not invent
  a second census.

Everything the executor claims about a run is a receipt: the action, the expected
identity, the source hash, the argv, the transport, the host's payload and — for
each write — whether a primitive id came back.  Netlist/render acceptance is a
separate read (``lceda_cli.collect_schematic_netlist_evidence`` /
``collect_schematic_render_evidence``); this module never declares a drawing
correct.
"""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from ..core.changeplan import (
    DRAW_MODULE_KIND,
    ChangePlan,
    ChangePlanError,
    PlanDrawFlag,
    PlanDrawPart,
    PlanDrawWire,
)
from ..core.model import is_ground_net
from ..lceda_cli import (
    LcedaCliAdapterError,
    _argv,
    _decode_stdout,
    subprocess_runner,
)

SCHEMA = "boardwise.lceda-apply/1"
SOURCE = "lceda-cli"

#: Half of the drawing grid: the acceptance `draw apply` states for a pin.
PIN_TOLERANCE = 2.5

#: The host's own ``documentType`` for a schematic page — the same constant the
#: page guard in every snippet compares (``__bwIdentity.documentType !== 1``).
#: The client repeats that comparison against the *returned* identity, because a
#: snippet that answered ``ok`` is not proof that its own guard ran.
SCHEMATIC_DOCUMENT_TYPE = 1

ACTION_DOC_LIST = "doc.list"
ACTION_DOC_OPEN = "doc.open"
ACTION_DOC_NEW = "sch.doc.new"
ACTION_PLACE_COMPONENT = "sch.place_component"
ACTION_PLACE_WIRE = "sch.place_wire"
ACTION_PLACE_POWER = "sch.place_power"
ACTION_PLACE_NETLABEL = "sch.place_netlabel"
ACTION_DOC_SAVE = "sch.doc.save"
ACTION_COMPONENT_PINS = "sch.component_pins"
ACTION_GEOMETRY = "sch.geometry"
ACTION_READBACK = "sch.readback"

WRITE_ACTIONS = frozenset({
    ACTION_DOC_NEW,
    ACTION_PLACE_COMPONENT,
    ACTION_PLACE_WIRE,
    ACTION_PLACE_POWER,
    ACTION_PLACE_NETLABEL,
    ACTION_DOC_SAVE,
})
READ_ACTIONS = frozenset({
    ACTION_DOC_LIST,
    ACTION_COMPONENT_PINS,
    ACTION_GEOMETRY,
    ACTION_READBACK,
})
FOCUS_ACTIONS = frozenset({ACTION_DOC_OPEN})
ACTIONS = WRITE_ACTIONS | READ_ACTIONS | FOCUS_ACTIONS

#: Actions whose snippet compares the focused **page**.  ``doc.list`` is the one
#: project-level read; ``sch.doc.new`` guards the project only because the page it
#: returns does not exist yet (it is reported, never assumed).
PAGE_SCOPED = frozenset({
    ACTION_PLACE_COMPONENT,
    ACTION_PLACE_WIRE,
    ACTION_PLACE_POWER,
    ACTION_PLACE_NETLABEL,
    ACTION_COMPONENT_PINS,
    ACTION_GEOMETRY,
    ACTION_READBACK,
    ACTION_DOC_SAVE,
})
PROJECT_SCOPED = frozenset({ACTION_DOC_LIST, ACTION_DOC_NEW})

RISK = {
    ACTION_DOC_LIST: "read",
    ACTION_COMPONENT_PINS: "read",
    ACTION_GEOMETRY: "read",
    ACTION_READBACK: "read",
    ACTION_DOC_OPEN: "focus",
    ACTION_DOC_NEW: "write",
    ACTION_PLACE_COMPONENT: "write",
    ACTION_PLACE_WIRE: "write",
    ACTION_PLACE_POWER: "write",
    ACTION_PLACE_NETLABEL: "write",
    ACTION_DOC_SAVE: "write",
}

NET_FLAG_KINDS = frozenset({"Ground", "Power"})
READBACK_KINDS = {
    "component": "sch_PrimitiveComponent",
    "wire": "sch_PrimitiveWire",
    "attribute": "sch_PrimitiveAttribute",
}
STATUSES = frozenset({"ok", "refused", "error", "unknown"})

#: The parameter literal is emitted with this exact prefix so a test (and the
#: receipts) can say what data was sent without parsing JavaScript.
PARAMS_PREFIX = "const __bwParams = "

Runner = Callable[[Sequence[str], float], Any]


class LcedaApplyError(ValueError):
    """A caller/plan/transport error, with a stable machine ``code``."""

    def __init__(self, code: str, message: str, **detail: Any) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail

    def as_dict(self) -> dict[str, Any]:
        row: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.detail:
            row["detail"] = dict(self.detail)
        return row


class LcedaApplyNotImplemented(LcedaApplyError):
    """The named action is outside this batch's closed capability list."""


class LcedaPlanError(LcedaApplyError):
    """The plan cannot be executed as it stands (nothing was spawned)."""


# ---------------------------------------------------------------------------
# JavaScript: fixed templates, JSON literals only
# ---------------------------------------------------------------------------

def _js(value: Any) -> str:
    """One JSON literal that is also a JavaScript literal.

    ``json.dumps`` is the only encoder; the two characters it leaves raw and a
    JavaScript parser does not accept inside a string (U+2028/U+2029) are escaped.
    """
    text = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False,
    )
    return text.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


_IDENTITY_PREFACE = """const __bwProject = await eda.dmt_Project.getCurrentProjectInfo();
const __bwDocument = await eda.dmt_SelectControl.getCurrentDocumentInfo();
const __bwPage = await eda.dmt_Schematic.getCurrentSchematicPageInfo();
const __bwExpected = @EXPECTED@;
const __bwIdentity = {
  projectUuid: __bwProject && __bwProject.uuid ? String(__bwProject.uuid) : null,
  pageUuid: __bwPage && __bwPage.uuid ? String(__bwPage.uuid) : null,
  documentUuid: __bwDocument && __bwDocument.uuid ? String(__bwDocument.uuid) : null,
  documentType: __bwDocument && __bwDocument.documentType != null
    ? __bwDocument.documentType : null
};
"""

_PAGE_GUARD = """const __bwRefusal = (__bwIdentity.documentType !== 1
  || __bwIdentity.projectUuid !== __bwExpected.projectUuid
  || __bwIdentity.pageUuid !== __bwExpected.pageUuid)
  ? {
      code: 'PAGE_MISMATCH',
      message: 'the focused schematic page is not the page this call was authorised for',
      detail: {expected: __bwExpected, actual: __bwIdentity}
    }
  : null;
if (__bwRefusal) {
  return {identity: __bwIdentity, refusal: __bwRefusal, payload: null};
}
"""

_PROJECT_GUARD = """const __bwRefusal = __bwIdentity.projectUuid !== __bwExpected.projectUuid
  ? {
      code: 'PROJECT_MISMATCH',
      message: 'the focused project is not the project this call was authorised for',
      detail: {expected: __bwExpected, actual: __bwIdentity}
    }
  : null;
if (__bwRefusal) {
  return {identity: __bwIdentity, refusal: __bwRefusal, payload: null};
}
"""

_RETURN = """
return {identity: __bwIdentity, refusal: null, payload: __bwPayload};
"""

_BODY_PLACE_COMPONENT = """const __bwParams = @PARAMS@;
let __bwDevice = null;
if (__bwParams.deviceUuid && __bwParams.libraryUuid) {
  __bwDevice = {
    uuid: __bwParams.deviceUuid,
    libraryUuid: __bwParams.libraryUuid,
    resolvedBy: 'device-pair'
  };
} else {
  let __bwHits = null;
  try {
    __bwHits = await eda.lib_Device.getByLcscIds(@LCSC@);
  } catch (__bwError) {
    return {
      identity: __bwIdentity,
      refusal: {
        code: 'LIBRARY_SEARCH_UNAVAILABLE',
        message: 'lib_Device.getByLcscIds threw: '
          + String(__bwError && __bwError.message ? __bwError.message : __bwError),
        detail: {lcsc: __bwParams.lcsc}
      },
      payload: null
    };
  }
  const __bwFirst = Array.isArray(__bwHits) ? __bwHits[0] : null;
  if (!__bwFirst || !__bwFirst.uuid || !__bwFirst.libraryUuid) {
    return {
      identity: __bwIdentity,
      refusal: {
        code: 'DEVICE_NOT_FOUND',
        message: 'LCSC ' + String(__bwParams.lcsc)
          + ' did not answer a device carrying BOTH a uuid and a libraryUuid',
        detail: {
          lcsc: __bwParams.lcsc,
          returned: Array.isArray(__bwHits) ? __bwHits.length : null,
          uuid: __bwFirst && __bwFirst.uuid ? String(__bwFirst.uuid) : null,
          libraryUuid: __bwFirst && __bwFirst.libraryUuid
            ? String(__bwFirst.libraryUuid) : null
        }
      },
      payload: null
    };
  }
  __bwDevice = {
    uuid: String(__bwFirst.uuid),
    libraryUuid: String(__bwFirst.libraryUuid),
    resolvedBy: 'lcsc'
  };
}
let __bwCreated = null;
let __bwWriteError = null;
try {
  __bwCreated = await eda.sch_PrimitiveComponent.create(
    {libraryType: 'Device', libraryUuid: __bwDevice.libraryUuid, uuid: __bwDevice.uuid},
    __bwParams.x,
    __bwParams.y,
    undefined,
    __bwParams.rotation,
    __bwParams.mirror === true,
    true,
    true
  );
} catch (__bwError) {
  __bwWriteError = {
    code: 'PLACEMENT_UNCONFIRMED',
    message: 'sch_PrimitiveComponent.create threw: '
      + String(__bwError && __bwError.message ? __bwError.message : __bwError),
    detail: {device: __bwDevice}
  };
}
if (!__bwWriteError && !__bwCreated) {
  __bwWriteError = {
    code: 'PLACEMENT_UNCONFIRMED',
    message: 'sch_PrimitiveComponent.create returned nothing; whether the part landed is unknown',
    detail: {device: __bwDevice}
  };
}
let __bwPrimitiveId = null;
if (!__bwWriteError) {
  try {
    __bwPrimitiveId = __bwCreated.getState_PrimitiveId
      ? await __bwCreated.getState_PrimitiveId() : null;
  } catch (__bwError) {
    __bwPrimitiveId = null;
  }
}
if (!__bwWriteError && __bwParams.designator) {
  if (__bwPrimitiveId == null) {
    __bwWriteError = {
      code: 'DESIGNATOR_UNCONFIRMED',
      message: 'the placed part carries no PrimitiveId, so the designator cannot be written',
      detail: {designator: __bwParams.designator}
    };
  } else {
    let __bwModified = null;
    try {
      __bwModified = await eda.sch_PrimitiveComponent.modify(
        String(__bwPrimitiveId), {designator: __bwParams.designator}
      );
    } catch (__bwError) {
      __bwWriteError = {
        code: 'DESIGNATOR_UNCONFIRMED',
        message: 'modify(designator) threw: '
          + String(__bwError && __bwError.message ? __bwError.message : __bwError),
        detail: {designator: __bwParams.designator, primitiveId: String(__bwPrimitiveId)}
      };
    }
    if (!__bwWriteError && !__bwModified) {
      __bwWriteError = {
        code: 'DESIGNATOR_UNCONFIRMED',
        message: 'modify(designator) was refused; the part would keep an auto-assigned name',
        detail: {designator: __bwParams.designator, primitiveId: String(__bwPrimitiveId)}
      };
    }
  }
}
const __bwPayload = {
  uuid: __bwPrimitiveId == null ? null : String(__bwPrimitiveId),
  device: __bwDevice,
  designator: __bwParams.designator ? __bwParams.designator : null,
  created: !__bwWriteError,
  writeError: __bwWriteError
};
"""

_BODY_PLACE_WIRE = """const __bwParams = @PARAMS@;
let __bwCreated = null;
let __bwWriteError = null;
try {
  __bwCreated = await eda.sch_PrimitiveWire.create(__bwParams.points, __bwParams.net);
} catch (__bwError) {
  __bwWriteError = {
    code: 'WIRE_UNCONFIRMED',
    message: 'sch_PrimitiveWire.create threw: '
      + String(__bwError && __bwError.message ? __bwError.message : __bwError),
    detail: {net: __bwParams.net, points: __bwParams.points}
  };
}
if (!__bwWriteError && !__bwCreated) {
  __bwWriteError = {
    code: 'WIRE_UNCONFIRMED',
    message: 'sch_PrimitiveWire.create returned nothing; whether the wire landed is unknown',
    detail: {net: __bwParams.net}
  };
}
let __bwPrimitiveId = null;
if (!__bwWriteError) {
  try {
    __bwPrimitiveId = __bwCreated.getState_PrimitiveId
      ? await __bwCreated.getState_PrimitiveId() : null;
  } catch (__bwError) {
    __bwPrimitiveId = null;
  }
}
const __bwPayload = {
  uuid: __bwPrimitiveId == null ? null : String(__bwPrimitiveId),
  net: __bwParams.net,
  points: __bwParams.points,
  created: !__bwWriteError,
  writeError: __bwWriteError
};
"""

_BODY_PLACE_POWER = """const __bwParams = @PARAMS@;
let __bwCreated = null;
let __bwWriteError = null;
try {
  __bwCreated = await eda.sch_PrimitiveComponent.createNetFlag(
    __bwParams.kind,
    __bwParams.net,
    __bwParams.x,
    __bwParams.y,
    __bwParams.rotation,
    __bwParams.mirror === true
  );
} catch (__bwError) {
  __bwWriteError = {
    code: 'FLAG_UNCONFIRMED',
    message: 'sch_PrimitiveComponent.createNetFlag threw: '
      + String(__bwError && __bwError.message ? __bwError.message : __bwError),
    detail: {kind: __bwParams.kind, net: __bwParams.net}
  };
}
if (!__bwWriteError && !__bwCreated) {
  __bwWriteError = {
    code: 'FLAG_UNCONFIRMED',
    message: 'createNetFlag returned nothing; whether the flag landed is unknown',
    detail: {kind: __bwParams.kind, net: __bwParams.net}
  };
}
let __bwPrimitiveId = null;
if (!__bwWriteError) {
  try {
    __bwPrimitiveId = __bwCreated.getState_PrimitiveId
      ? await __bwCreated.getState_PrimitiveId() : null;
  } catch (__bwError) {
    __bwPrimitiveId = null;
  }
}
const __bwPayload = {
  uuid: __bwPrimitiveId == null ? null : String(__bwPrimitiveId),
  kind: __bwParams.kind,
  net: __bwParams.net,
  created: !__bwWriteError,
  writeError: __bwWriteError
};
"""

_BODY_PLACE_NETLABEL = """const __bwParams = @PARAMS@;
let __bwCreated = null;
let __bwWriteError = null;
try {
  __bwCreated = await eda.sch_PrimitiveAttribute.createNetLabel(
    __bwParams.x, __bwParams.y, __bwParams.net
  );
} catch (__bwError) {
  __bwWriteError = {
    code: 'NETLABEL_UNCONFIRMED',
    message: 'createNetLabel threw: '
      + String(__bwError && __bwError.message ? __bwError.message : __bwError),
    detail: {net: __bwParams.net}
  };
}
if (!__bwWriteError && !__bwCreated) {
  __bwWriteError = {
    code: 'NETLABEL_UNCONFIRMED',
    message: 'createNetLabel returned nothing; whether the label landed is unknown',
    detail: {net: __bwParams.net}
  };
}
let __bwPrimitiveId = null;
if (!__bwWriteError) {
  try {
    __bwPrimitiveId = __bwCreated.getState_PrimitiveId
      ? await __bwCreated.getState_PrimitiveId() : null;
  } catch (__bwError) {
    __bwPrimitiveId = null;
  }
}
const __bwPayload = {
  uuid: __bwPrimitiveId == null ? null : String(__bwPrimitiveId),
  net: __bwParams.net,
  created: !__bwWriteError,
  writeError: __bwWriteError
};
"""

_BODY_DOC_SAVE = """const __bwParams = @PARAMS@;
let __bwAnswer = null;
let __bwThrew = null;
try {
  __bwAnswer = await eda.sch_Document.save();
} catch (__bwError) {
  __bwThrew = String(__bwError && __bwError.message ? __bwError.message : __bwError);
}
let __bwSaved = 'unknown';
if (!__bwThrew && __bwAnswer === true) { __bwSaved = true; }
if (!__bwThrew && __bwAnswer === false) { __bwSaved = false; }
const __bwPayload = {
  saved: __bwSaved,
  hostAnswer: __bwAnswer === true || __bwAnswer === false
    ? __bwAnswer
    : (__bwAnswer == null ? null : String(__bwAnswer)),
  threw: __bwThrew
};
"""

_BODY_DOC_NEW = """const __bwParams = @PARAMS@;
let __bwSchematic = null;
try {
  const __bwInfo = await eda.dmt_Schematic.getCurrentSchematicInfo();
  __bwSchematic = __bwInfo && __bwInfo.uuid ? String(__bwInfo.uuid) : null;
} catch (__bwError) {
  __bwSchematic = null;
}
if (!__bwSchematic) {
  try {
    const __bwPages = await eda.dmt_Schematic.getAllSchematicsInfo();
    const __bwFirstSchematic = Array.isArray(__bwPages) ? __bwPages[0] : null;
    __bwSchematic = __bwFirstSchematic && __bwFirstSchematic.uuid
      ? String(__bwFirstSchematic.uuid) : null;
  } catch (__bwError) {
    __bwSchematic = null;
  }
}
if (!__bwSchematic) {
  try {
    const __bwMade = await eda.dmt_Schematic.createSchematic(__bwParams.name);
    __bwSchematic = __bwMade ? String(__bwMade) : null;
  } catch (__bwError) {
    __bwSchematic = null;
  }
}
if (!__bwSchematic) {
  return {
    identity: __bwIdentity,
    refusal: {
      code: 'SCHEMATIC_UNAVAILABLE',
      message: 'no schematic sheet could be read or created; refusing to create a page',
      detail: {name: __bwParams.name}
    },
    payload: null
  };
}
let __bwPageUuid = null;
let __bwWriteError = null;
try {
  const __bwMadePage = await eda.dmt_Schematic.createSchematicPage(__bwSchematic);
  __bwPageUuid = __bwMadePage ? String(__bwMadePage) : null;
} catch (__bwError) {
  __bwWriteError = {
    code: 'PAGE_NOT_CREATED',
    message: 'createSchematicPage threw: '
      + String(__bwError && __bwError.message ? __bwError.message : __bwError),
    detail: {schematicUuid: __bwSchematic}
  };
}
if (!__bwWriteError && !__bwPageUuid) {
  __bwWriteError = {
    code: 'PAGE_NOT_CREATED',
    message: 'createSchematicPage returned no uuid',
    detail: {schematicUuid: __bwSchematic}
  };
}
let __bwFocused = false;
if (!__bwWriteError) {
  try {
    await eda.dmt_EditorControl.openDocument(__bwPageUuid);
    const __bwCurrent = await eda.dmt_Schematic.getCurrentSchematicPageInfo();
    __bwFocused = Boolean(__bwCurrent && String(__bwCurrent.uuid) === __bwPageUuid);
  } catch (__bwError) {
    __bwFocused = false;
  }
}
const __bwPayload = {
  schematicUuid: __bwSchematic,
  pageUuid: __bwPageUuid,
  focused: __bwFocused,
  writeError: __bwWriteError
};
"""

_BODY_DOC_LIST = """const __bwParams = @PARAMS@;
const __bwItems = await eda.dmt_Schematic.getAllSchematicsInfo();
const __bwSheets = [];
for (const __bwItem of Array.isArray(__bwItems) ? __bwItems : []) {
  __bwSheets.push({
    uuid: __bwItem && __bwItem.uuid ? String(__bwItem.uuid) : null,
    name: __bwItem && typeof __bwItem.name === 'string' ? __bwItem.name : null,
    itemType: __bwItem && __bwItem.itemType != null ? String(__bwItem.itemType) : null
  });
}
const __bwPayload = {
  projectUuid: __bwIdentity.projectUuid,
  pageUuid: __bwIdentity.pageUuid,
  schematics: __bwSheets,
  count: __bwSheets.length
};
"""

_BODY_DOC_OPEN = """const __bwParams = @PARAMS@;
let __bwFocused = false;
let __bwWriteError = null;
try {
  await eda.dmt_EditorControl.openDocument(__bwParams.pageUuid);
  const __bwCurrent = await eda.dmt_Schematic.getCurrentSchematicPageInfo();
  __bwFocused = Boolean(__bwCurrent && String(__bwCurrent.uuid) === __bwParams.pageUuid);
} catch (__bwError) {
  __bwWriteError = {
    code: 'FOCUS_UNCONFIRMED',
    message: 'openDocument threw: '
      + String(__bwError && __bwError.message ? __bwError.message : __bwError),
    detail: {pageUuid: __bwParams.pageUuid}
  };
}
const __bwPayload = {
  pageUuid: __bwParams.pageUuid,
  focused: __bwFocused,
  writeError: __bwWriteError
};
"""

_BODY_COMPONENT_PINS = """const __bwParams = @PARAMS@;
const __bwPins = await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(
  __bwParams.primitiveId
);
const __bwRows = [];
for (const __bwPin of Array.isArray(__bwPins) ? __bwPins : []) {
  const __bwRow = {};
  for (const __bwName of ['PrimitiveId', 'PinNumber', 'PinName', 'X', 'Y', 'Rotation']) {
    const __bwFn = __bwPin['getState_' + __bwName];
    if (typeof __bwFn === 'function') {
      try { __bwRow[__bwName] = await __bwFn.call(__bwPin); } catch (__bwError) {}
    }
  }
  __bwRows.push(__bwRow);
}
const __bwPayload = {
  primitiveId: __bwParams.primitiveId,
  returned: __bwRows.length,
  pins: __bwRows
};
"""

_BODY_READBACK = """const __bwParams = @PARAMS@;
const __bwPayload = {
  kind: __bwParams.kind,
  primitiveId: __bwParams.primitiveId,
  found: false,
  state: null,
  readError: null
};
const __bwNamespace = @NAMESPACE@;
const __bwApi = eda[__bwNamespace];
if (!__bwApi || typeof __bwApi.get !== 'function') {
  __bwPayload.readError = __bwNamespace + '.get is not available';
} else {
  let __bwPrimitive = null;
  try {
    __bwPrimitive = await __bwApi.get(__bwParams.primitiveId);
  } catch (__bwError) {
    __bwPayload.readError = __bwNamespace + '.get threw: '
      + String(__bwError && __bwError.message ? __bwError.message : __bwError);
  }
  if (!__bwPayload.readError && !__bwPrimitive) {
    __bwPayload.readError = __bwNamespace + '.get(' + __bwParams.primitiveId
      + ') returned nothing';
  }
  if (!__bwPayload.readError) {
    __bwPayload.found = true;
    const __bwState = {};
    for (const __bwName of ['PrimitiveId', 'X', 'Y', 'Rotation', 'Net', 'Designator', 'Name']) {
      const __bwFn = __bwPrimitive['getState_' + __bwName];
      if (typeof __bwFn === 'function') {
        try { __bwState[__bwName] = await __bwFn.call(__bwPrimitive); } catch (__bwError) {}
      }
    }
    __bwPayload.state = __bwState;
  }
}
"""

_BODY_GEOMETRY = """const __bwParams = @PARAMS@;
const __bwStops = [];
if (typeof Object !== 'undefined' && Object !== null && Object.prototype) {
  __bwStops.push(Object.prototype);
}
try {
  __bwStops.push(Object.getPrototypeOf(() => {}));
} catch (__bwError) {}

const __bwReadMember = (__bwObj, __bwKey) => {
  try {
    return {value: __bwObj === null || __bwObj === undefined ? undefined : __bwObj[__bwKey]};
  } catch (__bwError) {
    return {error: String(__bwError && __bwError.message ? __bwError.message : __bwError)};
  }
};

const __bwWalkNames = (__bwObject, __bwFilter, __bwErrors) => {
  const __bwNames = [];
  const __bwSeen = new Set();
  let __bwCurrent = __bwObject;
  let __bwLevel = 0;
  while (__bwCurrent !== null && __bwCurrent !== undefined
    && __bwStops.indexOf(__bwCurrent) === -1) {
    if (__bwLevel > 32) {
      __bwErrors.push('prototype chain deeper than 32 levels; stopped');
      break;
    }
    try {
      for (const __bwName of Object.getOwnPropertyNames(__bwCurrent)) {
        if (__bwSeen.has(__bwName) || !__bwFilter(__bwName)) continue;
        __bwSeen.add(__bwName);
        __bwNames.push(__bwName);
      }
    } catch (__bwError) {
      __bwErrors.push('getOwnPropertyNames at level ' + __bwLevel + ': '
        + String(__bwError && __bwError.message ? __bwError.message : __bwError));
    }
    try {
      __bwCurrent = Object.getPrototypeOf(__bwCurrent);
    } catch (__bwError) {
      __bwErrors.push('getPrototypeOf at level ' + __bwLevel + ': '
        + String(__bwError && __bwError.message ? __bwError.message : __bwError));
      __bwCurrent = null;
    }
    __bwLevel += 1;
  }
  return __bwNames;
};

const __bwGetState = async (__bwObj, __bwName, __bwErrors) => {
  let __bwFn;
  try {
    __bwFn = __bwObj === null || __bwObj === undefined
      ? undefined : __bwObj['getState_' + __bwName];
  } catch (__bwError) {
    __bwErrors.push('read getState_' + __bwName + ': '
      + String(__bwError && __bwError.message ? __bwError.message : __bwError));
    return undefined;
  }
  if (typeof __bwFn !== 'function') return undefined;
  try {
    return await __bwFn.call(__bwObj);
  } catch (__bwError) {
    __bwErrors.push('call getState_' + __bwName + ': '
      + String(__bwError && __bwError.message ? __bwError.message : __bwError));
    return undefined;
  }
};

const __bwReadAttributeField = async (__bwObj, __bwName) => {
  let __bwFn;
  try {
    __bwFn = __bwObj === null || __bwObj === undefined
      ? undefined : __bwObj['getState_' + __bwName];
  } catch (__bwError) {
    return {error: 'read getState_' + __bwName + ': '
      + String(__bwError && __bwError.message ? __bwError.message : __bwError)};
  }
  if (typeof __bwFn !== 'function') {
    return {error: 'getState_' + __bwName + ' is not present on this host'};
  }
  try {
    return {value: await __bwFn.call(__bwObj)};
  } catch (__bwError) {
    return {error: 'call getState_' + __bwName + ': '
      + String(__bwError && __bwError.message ? __bwError.message : __bwError)};
  }
};

const __bwDeepDump = async (__bwValue, __bwDepth, __bwMaxDepth, __bwMaxArray, __bwErrors) => {
  if (__bwValue === null || __bwValue === undefined) return null;
  const __bwType = typeof __bwValue;
  if (__bwType === 'string' || __bwType === 'number' || __bwType === 'boolean') {
    return __bwValue;
  }
  if (__bwType !== 'object' && __bwType !== 'function') return null;
  if (__bwDepth >= __bwMaxDepth) return {__truncated: true};
  if (Array.isArray(__bwValue)) {
    if (__bwValue.length > __bwMaxArray) {
      return {__truncated: true, length: __bwValue.length};
    }
    const __bwList = [];
    for (const __bwItem of __bwValue) {
      __bwList.push(await __bwDeepDump(
        __bwItem, __bwDepth + 1, __bwMaxDepth, __bwMaxArray, __bwErrors,
      ));
    }
    return __bwList;
  }
  try {
    if (typeof Blob !== 'undefined' && __bwValue instanceof Blob) {
      return {__blob: __bwValue.size === undefined ? null : __bwValue.size};
    }
    if (typeof File !== 'undefined' && __bwValue instanceof File) {
      return {__blob: __bwValue.size === undefined ? null : __bwValue.size};
    }
  } catch (__bwError) {}
  const __bwOut = {};
  const __bwNames = new Set();
  for (const __bwName of __bwWalkNames(
    __bwValue, (__bwKey) => __bwKey.indexOf('getState_') === 0, __bwErrors,
  )) {
    __bwNames.add(__bwName.slice('getState_'.length));
  }
  for (const __bwName of __bwNames) {
    const __bwRead = await __bwGetState(__bwValue, __bwName, __bwErrors);
    if (__bwRead === undefined) continue;
    __bwOut[__bwName] = await __bwDeepDump(
      __bwRead, __bwDepth + 1, __bwMaxDepth, __bwMaxArray, __bwErrors,
    );
  }
  if (Object.keys(__bwOut).length === 0) {
    const __bwOwn = __bwWalkNames(
      __bwValue, (__bwKey) => __bwKey !== 'constructor', __bwErrors,
    ).slice(0, 64);
    for (const __bwKey of __bwOwn) {
      const __bwMember = __bwReadMember(__bwValue, __bwKey);
      if (__bwMember.error !== undefined) {
        __bwErrors.push('read ' + __bwKey + ': ' + __bwMember.error);
        continue;
      }
      if (typeof __bwMember.value === 'function') {
        if (__bwKey.indexOf('getState_') !== 0) continue;
        let __bwCalled;
        try {
          __bwCalled = await __bwMember.value.call(__bwValue);
        } catch (__bwError) {
          __bwErrors.push('call ' + __bwKey + ': '
            + String(__bwError && __bwError.message ? __bwError.message : __bwError));
          continue;
        }
        if (__bwCalled === undefined) continue;
        __bwOut[__bwKey] = await __bwDeepDump(
          __bwCalled, __bwDepth + 1, __bwMaxDepth, __bwMaxArray, __bwErrors,
        );
        continue;
      }
      __bwOut[__bwKey] = await __bwDeepDump(
        __bwMember.value, __bwDepth + 1, __bwMaxDepth, __bwMaxArray, __bwErrors,
      );
    }
  }
  return __bwOut;
};

const __bwGeometryFrom = async (__bwNamespace, __bwNsRead) => {
  const __bwNs = __bwNsRead.value;
  if (__bwNsRead.error !== undefined || !__bwNs || typeof __bwNs !== 'object') {
    return {
      available: false,
      items: [],
      reason: 'read ' + __bwNamespace + ': '
        + (__bwNsRead.error === undefined ? 'absent' : __bwNsRead.error)
    };
  }
  const __bwIdRead = __bwReadMember(__bwNs, 'getAllPrimitiveId');
  const __bwIdFn = __bwIdRead.value;
  let __bwRaw = null;
  let __bwMode = 'ids';
  if (typeof __bwIdFn === 'function') {
    try {
      __bwRaw = await __bwIdFn.call(__bwNs);
    } catch (__bwError) {
      return {available: false, items: [], reason: 'call ' + __bwNamespace
        + '.getAllPrimitiveId(): '
        + String(__bwError && __bwError.message ? __bwError.message : __bwError)};
    }
  } else {
    const __bwAllRead = __bwReadMember(__bwNs, 'getAll');
    const __bwAll = __bwAllRead.value;
    if (typeof __bwAll !== 'function') {
      return {
        available: false,
        items: [],
        reason: 'read ' + __bwNamespace + '.getAllPrimitiveId / getAll: '
          + (__bwIdRead.error !== undefined ? __bwIdRead.error
            : (__bwAllRead.error === undefined ? 'not a function' : __bwAllRead.error))
      };
    }
    __bwMode = 'all';
    try {
      __bwRaw = await __bwAll.call(__bwNs);
    } catch (__bwError) {
      return {available: false, items: [], reason: 'call ' + __bwNamespace
        + '.getAll(): '
        + String(__bwError && __bwError.message ? __bwError.message : __bwError)};
    }
  }
  if (!Array.isArray(__bwRaw)) {
    return {
      available: false,
      items: [],
      reason: __bwNamespace + (__bwMode === 'ids' ? '.getAllPrimitiveId' : '.getAll')
        + ' answered ' + (__bwRaw === undefined ? 'undefined' : typeof __bwRaw)
        + ' instead of an array — the list is unknown, not empty'
    };
  }
  const __bwOut = [];
  const __bwFailures = [];
  const __bwReadErrors = [];
  for (const __bwEntry of __bwRaw) {
    try {
      let __bwPrimitive = __bwEntry;
      if (__bwMode === 'ids') {
        const __bwGetRead = __bwReadMember(__bwNs, 'get');
        const __bwGet = __bwGetRead.value;
        if (typeof __bwGet !== 'function') {
          return {
            available: false,
            items: [],
            reason: 'read ' + __bwNamespace + '.get: '
              + (__bwGetRead.error === undefined ? 'not a function' : __bwGetRead.error)
          };
        }
        __bwPrimitive = await __bwGet.call(__bwNs, String(__bwEntry));
        if (__bwPrimitive === null || __bwPrimitive === undefined) {
          throw new Error('get(' + String(__bwEntry) + ') returned nothing');
        }
      }
      const __bwId = await __bwGetState(__bwPrimitive, 'PrimitiveId', __bwReadErrors);
      __bwOut.push({
        primitiveId: __bwId === null || __bwId === undefined ? null : String(__bwId),
        state: await __bwDeepDump(__bwPrimitive, 0, 4, 512, __bwReadErrors)
      });
    } catch (__bwError) {
      __bwFailures.push(String(__bwError && __bwError.message
        ? __bwError.message : __bwError));
    }
  }
  const __bwProblems = [];
  for (const __bwFailure of __bwFailures) {
    __bwProblems.push('primitive skipped: ' + __bwFailure);
  }
  for (const __bwReadError of __bwReadErrors) __bwProblems.push(__bwReadError);
  const __bwSection = {available: true, items: __bwOut};
  if (__bwProblems.length) {
    __bwSection.reason = __bwProblems.length + ' read(s) failed; first: '
      + __bwProblems[0];
  }
  return __bwSection;
};

const __bwWireNets = (__bwWires) => {
  const __bwNets = new Map();
  for (const __bwItem of __bwWires.items) {
    const __bwId = __bwItem && __bwItem.primitiveId !== null
      && __bwItem.primitiveId !== undefined ? String(__bwItem.primitiveId) : '';
    if (!__bwId) continue;
    const __bwState = __bwItem && __bwItem.state ? __bwItem.state : {};
    const __bwNet = __bwState.Net;
    __bwNets.set(
      __bwId, __bwNet === null || __bwNet === undefined ? '' : String(__bwNet),
    );
  }
  return {
    available: __bwWires.available === true && !__bwWires.reason,
    nets: __bwNets,
    reason: __bwWires.reason
  };
};

const __bwNetlabelsFromAttributes = async (__bwWires) => {
  const __bwNsRead = __bwReadMember(eda, 'sch_PrimitiveAttribute');
  const __bwNs = __bwNsRead.value;
  if (__bwNsRead.error !== undefined || !__bwNs || typeof __bwNs !== 'object') {
    return {available: false, items: [], reason: 'read sch_PrimitiveAttribute '
      + '(no sch_PrimitiveNetLabel on this host): '
      + (__bwNsRead.error === undefined ? 'absent' : __bwNsRead.error)};
  }
  const __bwAllRead = __bwReadMember(__bwNs, 'getAll');
  const __bwAll = __bwAllRead.value;
  if (typeof __bwAll !== 'function') {
    return {available: false, items: [], reason: 'read '
      + 'sch_PrimitiveAttribute.getAll (no sch_PrimitiveNetLabel on this host): '
      + (__bwAllRead.error === undefined ? 'not a function' : __bwAllRead.error)};
  }
  let __bwRaw;
  try {
    __bwRaw = await __bwAll.call(__bwNs);
  } catch (__bwError) {
    return {available: false, items: [], reason: 'call '
      + 'sch_PrimitiveAttribute.getAll() (no sch_PrimitiveNetLabel on this host): '
      + String(__bwError && __bwError.message ? __bwError.message : __bwError)};
  }
  if (!Array.isArray(__bwRaw)) {
    return {available: false, items: [], reason: 'sch_PrimitiveAttribute.getAll '
      + 'answered ' + (__bwRaw === undefined ? 'undefined' : typeof __bwRaw)
      + ' instead of an array — the attribute list is unknown, not empty'};
  }
  const __bwOut = [];
  const __bwReadErrors = [];
  const __bwWireInfo = __bwWireNets(__bwWires);
  let __bwIndex = 0;
  for (const __bwItem of __bwRaw) {
    const __bwLabel = 'attribute[' + __bwIndex + ']';
    __bwIndex += 1;
    const __bwKey = await __bwReadAttributeField(__bwItem, 'Key');
    if (__bwKey.error !== undefined) {
      return {available: false, items: [], reason: __bwLabel + ': ' + __bwKey.error
        + ' — this attribute cannot be classified, so the net-label list is '
        + 'unknown, not empty'};
    }
    if (__bwKey.value === 'NET') {
      const __bwId = await __bwGetState(__bwItem, 'PrimitiveId', __bwReadErrors);
      __bwOut.push({
        primitiveId: __bwId === null || __bwId === undefined ? null : String(__bwId),
        state: await __bwDeepDump(__bwItem, 0, 4, 512, __bwReadErrors)
      });
      continue;
    }
    if (__bwKey.value !== 'Name') continue;
    const __bwValue = await __bwReadAttributeField(__bwItem, 'Value');
    if (__bwValue.error !== undefined) {
      return {available: false, items: [], reason: __bwLabel + ': '
        + __bwValue.error + ' — a Name attribute value cannot be read, so the '
        + 'net-label list is unknown, not empty'};
    }
    const __bwName = __bwValue.value === null || __bwValue.value === undefined
      ? '' : String(__bwValue.value);
    if (!__bwName) continue;
    const __bwParentRead = await __bwReadAttributeField(__bwItem, 'ParentPrimitiveId');
    if (__bwParentRead.error !== undefined) {
      return {available: false, items: [], reason: __bwLabel + ': '
        + __bwParentRead.error + ' — a Name attribute parent cannot be read, so the '
        + 'net-label list is unknown, not empty'};
    }
    const __bwParent = __bwParentRead.value === null
      || __bwParentRead.value === undefined ? '' : String(__bwParentRead.value);
    if (!__bwParent) continue;
    if (!__bwWireInfo.available) {
      return {available: false, items: [], reason: 'the wire dump could not be '
        + 'read (' + (__bwWireInfo.reason === undefined ? 'absent'
          : __bwWireInfo.reason) + '), so a Name attribute cannot be shown to sit '
        + 'on a wire — the net-label list is unknown, not empty'};
    }
    const __bwWireNet = __bwWireInfo.nets.get(__bwParent);
    if (__bwWireNet === undefined || __bwWireNet === ''
      || __bwWireNet !== __bwName) continue;
    const __bwId = await __bwGetState(__bwItem, 'PrimitiveId', __bwReadErrors);
    __bwOut.push({
      primitiveId: __bwId === null || __bwId === undefined ? null : String(__bwId),
      state: await __bwDeepDump(__bwItem, 0, 4, 512, __bwReadErrors)
    });
  }
  if (__bwReadErrors.length) {
    return {available: false, items: [], reason: __bwReadErrors.length
      + ' read(s) failed; first: ' + __bwReadErrors[0]};
  }
  return {available: true, items: __bwOut};
};

const __bwNetlabels = async (__bwWires) => {
  const __bwNsRead = __bwReadMember(eda, 'sch_PrimitiveNetLabel');
  const __bwNativeAbsent = __bwNsRead.error === undefined
    && (__bwNsRead.value === undefined || __bwNsRead.value === null);
  if (!__bwNativeAbsent) {
    return await __bwGeometryFrom('sch_PrimitiveNetLabel', __bwNsRead);
  }
  return await __bwNetlabelsFromAttributes(__bwWires);
};

const __bwSections = {};
__bwSections.sch_PrimitiveComponent = await __bwGeometryFrom(
  'sch_PrimitiveComponent', __bwReadMember(eda, 'sch_PrimitiveComponent'),
);
const __bwWires = await __bwGeometryFrom(
  'sch_PrimitiveWire', __bwReadMember(eda, 'sch_PrimitiveWire'),
);
__bwSections.sch_PrimitiveWire = __bwWires;
__bwSections.sch_PrimitivePin = await __bwGeometryFrom(
  'sch_PrimitivePin', __bwReadMember(eda, 'sch_PrimitivePin'),
);
__bwSections.sch_PrimitiveNetLabel = await __bwNetlabels(__bwWires);
__bwSections.sch_PrimitiveText = await __bwGeometryFrom(
  'sch_PrimitiveText', __bwReadMember(eda, 'sch_PrimitiveText'),
);
__bwSections.sch_PrimitiveBus = await __bwGeometryFrom(
  'sch_PrimitiveBus', __bwReadMember(eda, 'sch_PrimitiveBus'),
);
__bwSections.sch_PrimitiveCircle = await __bwGeometryFrom(
  'sch_PrimitiveCircle', __bwReadMember(eda, 'sch_PrimitiveCircle'),
);
__bwSections.sch_PrimitiveRectangle = await __bwGeometryFrom(
  'sch_PrimitiveRectangle', __bwReadMember(eda, 'sch_PrimitiveRectangle'),
);
__bwSections.sch_PrimitiveArc = await __bwGeometryFrom(
  'sch_PrimitiveArc', __bwReadMember(eda, 'sch_PrimitiveArc'),
);
__bwSections.sch_PrimitivePolygon = await __bwGeometryFrom(
  'sch_PrimitivePolygon', __bwReadMember(eda, 'sch_PrimitivePolygon'),
);
const __bwPayload = {
  pageUuid: __bwIdentity.pageUuid,
  sections: __bwSections
};
"""

_BODIES = {
    ACTION_PLACE_COMPONENT: _BODY_PLACE_COMPONENT,
    ACTION_PLACE_WIRE: _BODY_PLACE_WIRE,
    ACTION_PLACE_POWER: _BODY_PLACE_POWER,
    ACTION_PLACE_NETLABEL: _BODY_PLACE_NETLABEL,
    ACTION_DOC_SAVE: _BODY_DOC_SAVE,
    ACTION_DOC_NEW: _BODY_DOC_NEW,
    ACTION_DOC_LIST: _BODY_DOC_LIST,
    ACTION_DOC_OPEN: _BODY_DOC_OPEN,
    ACTION_COMPONENT_PINS: _BODY_COMPONENT_PINS,
    ACTION_READBACK: _BODY_READBACK,
    ACTION_GEOMETRY: _BODY_GEOMETRY,
}


def build_source(
    action: str,
    params: Mapping[str, Any],
    *,
    expected_project_uuid: str,
    expected_page_uuid: str | None,
) -> str:
    """Return the one fixed snippet for ``action`` with JSON literals filled in.

    No caller string is ever spliced into the JavaScript except through
    :func:`_js`; the action itself only selects a template.
    """
    if action not in _BODIES:
        raise LcedaApplyNotImplemented(
            "NOT_IMPLEMENTED",
            f"action {action!r} is outside this batch's closed write set",
            action=action,
            supported=sorted(ACTIONS),
        )
    expected = {"projectUuid": expected_project_uuid, "pageUuid": expected_page_uuid}
    guard = _PAGE_GUARD if action in PAGE_SCOPED else _PROJECT_GUARD
    body = _BODIES[action].replace("@PARAMS@", _js(dict(params)))
    if action == ACTION_PLACE_COMPONENT:
        # The measured production resolver: one call, one `[lcsc]` array literal.
        # A pure deviceUuid+libraryUuid call never enters this branch, but the
        # placeholder must still be replaced or the emitted JavaScript is invalid.
        lcsc_values = [str(params["lcsc"])] if params.get("lcsc") else []
        body = body.replace("@LCSC@", _js(lcsc_values))
    if action == ACTION_READBACK:
        namespace = READBACK_KINDS[str(params.get("kind"))]
        body = body.replace("@NAMESPACE@", _js(namespace))
    return (
        _IDENTITY_PREFACE.replace("@EXPECTED@", _js(expected))
        + guard
        + body
        + _RETURN
    )


# ---------------------------------------------------------------------------
# Parameter validation — every refusal here happens before a process exists
# ---------------------------------------------------------------------------

def _number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise LcedaApplyError("INVALID_PARAMS", f"{name} must be a number", field=name)
    if value != value or value in (float("inf"), float("-inf")):
        raise LcedaApplyError("INVALID_PARAMS", f"{name} must be finite", field=name)
    return float(value)


def _text(value: Any, name: str, *, blank: bool = False) -> str:
    if not isinstance(value, str) or value != value.strip() or (not blank and not value):
        raise LcedaApplyError(
            "INVALID_PARAMS", f"{name} must be a non-blank string without surrounding whitespace",
            field=name,
        )
    return value


def _bool(value: Any, name: str) -> bool:
    if not isinstance(value, bool):
        raise LcedaApplyError("INVALID_PARAMS", f"{name} must be a bool", field=name)
    return value


def _keys(params: Mapping[str, Any], allowed: frozenset[str], action: str) -> None:
    unknown = sorted(set(params) - allowed)
    if unknown:
        raise LcedaApplyError(
            "INVALID_PARAMS", f"{action} does not accept {unknown}", action=action,
            unknown=unknown,
        )


_COMPONENT_KEYS = frozenset({
    "x", "y", "rotation", "mirror", "designator", "deviceUuid", "libraryUuid", "lcsc",
})


def validate_params(action: str, params: Mapping[str, Any]) -> dict[str, Any]:
    """Normalize one action's parameters, raising before anything is spawned."""
    if action not in ACTIONS:
        raise LcedaApplyNotImplemented(
            "NOT_IMPLEMENTED",
            f"action {action!r} is outside this batch's closed write set",
            action=action, supported=sorted(ACTIONS),
        )
    if not isinstance(params, Mapping):
        raise LcedaApplyError("INVALID_PARAMS", "params must be a mapping")

    if action == ACTION_DOC_LIST:
        _keys(params, frozenset(), action)
        return {}

    if action == ACTION_DOC_SAVE:
        _keys(params, frozenset(), action)
        return {}

    if action == ACTION_GEOMETRY:
        _keys(params, frozenset(), action)
        return {}

    if action == ACTION_DOC_NEW:
        _keys(params, frozenset({"name"}), action)
        name = params.get("name", "boardwise")
        return {"name": _text(name, "name")[:64]}

    if action == ACTION_DOC_OPEN:
        _keys(params, frozenset({"pageUuid"}), action)
        return {"pageUuid": _text(params.get("pageUuid"), "pageUuid")}

    if action == ACTION_PLACE_COMPONENT:
        _keys(params, _COMPONENT_KEYS, action)
        device_uuid = params.get("deviceUuid")
        library_uuid = params.get("libraryUuid")
        lcsc = params.get("lcsc")
        if (device_uuid in (None, "")) != (library_uuid in (None, "")):
            raise LcedaApplyError(
                "INVALID_PARAMS",
                "deviceUuid and libraryUuid must be given together (a device without its "
                "library names nothing)",
            )
        if not device_uuid and not lcsc:
            raise LcedaApplyError(
                "INVALID_PARAMS",
                "sch.place_component needs deviceUuid+libraryUuid or lcsc",
            )
        row: dict[str, Any] = {
            "x": _number(params.get("x"), "x"),
            "y": _number(params.get("y"), "y"),
            "rotation": _number(params.get("rotation", 0), "rotation"),
            "mirror": _bool(params.get("mirror", False), "mirror"),
        }
        if device_uuid:
            row["deviceUuid"] = _text(device_uuid, "deviceUuid")
            row["libraryUuid"] = _text(library_uuid, "libraryUuid")
        if lcsc:
            row["lcsc"] = _text(lcsc, "lcsc")
        designator = params.get("designator")
        if designator is not None:
            row["designator"] = _text(designator, "designator")
        return row

    if action == ACTION_PLACE_WIRE:
        _keys(params, frozenset({"points", "net"}), action)
        points = params.get("points")
        if not isinstance(points, (list, tuple)) or len(points) < 4 or len(points) % 2:
            raise LcedaApplyError(
                "INVALID_PARAMS",
                "points must be a flat [x1, y1, x2, y2, ...] list of at least two points",
            )
        flat = [_number(value, f"points[{index}]") for index, value in enumerate(points)]
        if len(flat) < 4:
            raise LcedaApplyError("INVALID_PARAMS", "points must carry at least two points")
        net = params.get("net")
        if net is not None:
            net = _text(net, "net")
        else:
            net = ""
        return {"points": flat, "net": net}

    if action == ACTION_PLACE_POWER:
        _keys(params, frozenset({"kind", "net", "x", "y", "rotation", "mirror"}), action)
        kind = params.get("kind")
        if kind not in NET_FLAG_KINDS:
            raise LcedaApplyError(
                "INVALID_PARAMS",
                f"kind must be one of {sorted(NET_FLAG_KINDS)}",
                field="kind",
            )
        return {
            "kind": kind,
            "net": _text(params.get("net"), "net"),
            "x": _number(params.get("x"), "x"),
            "y": _number(params.get("y"), "y"),
            "rotation": _number(params.get("rotation", 0), "rotation"),
            "mirror": _bool(params.get("mirror", False), "mirror"),
        }

    if action == ACTION_PLACE_NETLABEL:
        _keys(params, frozenset({"net", "x", "y"}), action)
        return {
            "net": _text(params.get("net"), "net"),
            "x": _number(params.get("x"), "x"),
            "y": _number(params.get("y"), "y"),
        }

    if action == ACTION_COMPONENT_PINS:
        _keys(params, frozenset({"primitiveId"}), action)
        return {"primitiveId": _text(params.get("primitiveId"), "primitiveId")}

    if action == ACTION_READBACK:
        _keys(params, frozenset({"kind", "primitiveId"}), action)
        kind = params.get("kind")
        if kind not in READBACK_KINDS:
            raise LcedaApplyError(
                "INVALID_PARAMS", f"kind must be one of {sorted(READBACK_KINDS)}", field="kind",
            )
        return {"kind": kind, "primitiveId": _text(params.get("primitiveId"), "primitiveId")}

    raise LcedaApplyNotImplemented(
        "NOT_IMPLEMENTED", f"action {action!r} is outside this batch's closed write set",
        action=action,
    )


# ---------------------------------------------------------------------------
# The executor
# ---------------------------------------------------------------------------

def _uuid(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise LcedaApplyError(
            "INVALID_IDENTITY",
            f"{name} must be a non-blank UUID without surrounding whitespace",
            field=name,
        )
    return value


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _plan_number(value: Any, name: str) -> None:
    """One planned coordinate/pose: a finite number, checked before any action."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise LcedaPlanError(
            "INVALID_PLAN",
            f"{name} is {value!r}, not a number; the plan's own geometry cannot be "
            "trusted and nothing was written",
        )
    try:
        finite = math.isfinite(value)
    except OverflowError:  # an integer too large for a float is not a coordinate
        finite = False
    if not finite:
        raise LcedaPlanError(
            "INVALID_PLAN",
            f"{name} is {value!r}, not a finite number; the plan's own geometry cannot "
            "be trusted and nothing was written",
        )


def _geometry_shape_problem(geometry: Any) -> str | None:
    """Why this payload cannot be handed to the census, or ``None``.

    A *shape* statement, not a census: the counters and the digest are
    ``drawapply``'s judgement alone. ``sch.geometry``'s contract is the flat
    ``components``/``wires``/``pins``/``netlabels`` sections (plus the six drawing
    ones) with ``meta.available``; a payload without that shape is read by the census
    as an **empty page**, which would accuse a hand edit that never happened. The
    transport's own snippet answers a ``sections`` document instead, so a declared
    baseline is refused here rather than compared against nothing.
    """
    from . import drawapply

    if not isinstance(geometry, Mapping):
        return "the geometry read carried no object, so the page cannot be compared"
    meta = geometry.get("meta")
    available = meta.get("available") if isinstance(meta, Mapping) else None
    if not isinstance(available, Mapping):
        return (
            "the geometry this transport reads is not the census-shaped dump "
            "sch.geometry promises (no meta.available), so the plan's baseline cannot be "
            "compared; the plan is refused rather than read as an empty page"
        )
    for section in drawapply.GEOMETRY_SECTIONS:
        if available.get(section) is not True:
            return (
                f"the page's {section!r} section could not be read "
                f"({available.get(section)!r}), so the page's census is unknown"
            )
        if not isinstance(geometry.get(section), list):
            return f"the page's {section!r} section is not a primitive list"
    return None


#: The connector's ten ``sch.geometry`` namespaces, mapped to the section key the
#: flat dump uses. Order is the read order in ``_BODY_GEOMETRY`` and the order a
#: projection reports a missing section in.
OFFICIAL_GEOMETRY_SECTIONS: dict[str, str] = {
    "sch_PrimitiveComponent": "components",
    "sch_PrimitiveWire": "wires",
    "sch_PrimitivePin": "pins",
    "sch_PrimitiveNetLabel": "netlabels",
    "sch_PrimitiveText": "texts",
    "sch_PrimitiveBus": "buses",
    "sch_PrimitiveCircle": "circles",
    "sch_PrimitiveRectangle": "rectangles",
    "sch_PrimitiveArc": "arcs",
    "sch_PrimitivePolygon": "polygons",
}


def _official_primitive_id(entry: Mapping[str, Any], state: Mapping[str, Any]) -> str:
    """The primitive's id, from the row's own key or its dumped state."""
    for candidate in (entry.get("primitiveId"), state.get("PrimitiveId")):
        if isinstance(candidate, str) and candidate.strip():
            return candidate
        if isinstance(candidate, int) and not isinstance(candidate, bool):
            return str(candidate)
    return ""


def _project_official_sections(
    geometry: Any, expected_page_uuid: str,
) -> tuple[dict[str, Any] | None, str | None]:
    """Project the transport's ``sections`` answer onto a flat geometry dump.

    This is a *projection*, not a census: the rows are the host's own
    ``primitiveId`` + deep state and the counters/digest stay
    ``drawapply.guard_problems``' decision. Every section must be present, marked
    available, free of a disclosed read failure, a list, and every item a mapping
    whose ``state`` is a mapping carrying a non-empty id unique inside its section
    — a section that failed is **unknown**, never an empty page, so anything short
    of that is returned as the refusal sentence with no projection.
    """
    if not isinstance(geometry, Mapping):
        return None, "the geometry read carried no object, so the page cannot be compared"
    sections = geometry.get("sections")
    if not isinstance(sections, Mapping):
        return None, "the official geometry answer carries no sections object"
    page_uuid = geometry.get("pageUuid")
    if page_uuid != expected_page_uuid:
        return None, (
            f"the official geometry read is for page {page_uuid!r}, not the authorised "
            f"page {expected_page_uuid!r}; the plan's baseline cannot be compared"
        )
    flat: dict[str, Any] = {}
    for namespace, key in OFFICIAL_GEOMETRY_SECTIONS.items():
        section = sections.get(namespace)
        if not isinstance(section, Mapping):
            return None, (
                f"the official geometry did not carry the {namespace!r} section, so the "
                f"page's {key!r} census is unknown"
            )
        if section.get("available") is not True:
            return None, (
                f"the page's {namespace!r} section could not be read "
                f"({section.get('available')!r}), so the page's {key!r} census is unknown"
            )
        reason = section.get("reason")
        if reason not in (None, ""):
            return None, (
                f"the page's {namespace!r} section discloses a read failure "
                f"({reason!r}), so the page's {key!r} census is unknown"
            )
        read_errors = section.get("readErrors")
        if read_errors:
            return None, (
                f"the page's {namespace!r} section discloses readErrors "
                f"({read_errors!r}), so the page's {key!r} census is unknown"
            )
        items = section.get("items")
        if not isinstance(items, list):
            return None, (
                f"the page's {namespace!r} section is not a primitive list, so the "
                f"page's {key!r} census is unknown"
            )
        rows: list[dict[str, Any]] = []
        seen: set[str] = set()
        for index, item in enumerate(items):
            if not isinstance(item, Mapping):
                return None, (
                    f"the page's {namespace!r} item {index} is not a mapping, so the "
                    f"page's {key!r} census is unknown"
                )
            state = item.get("state")
            if not isinstance(state, Mapping):
                return None, (
                    f"the page's {namespace!r} item {index} carries no state mapping, "
                    f"so the page's {key!r} census is unknown"
                )
            primitive_id = _official_primitive_id(item, state)
            if not primitive_id:
                return None, (
                    f"the page's {namespace!r} item {index} carries no primitiveId, so "
                    f"the page's {key!r} census is unknown"
                )
            if primitive_id in seen:
                return None, (
                    f"the page's {namespace!r} section carries primitiveId "
                    f"{primitive_id!r} twice, so the page's {key!r} census cannot be "
                    "addressed"
                )
            seen.add(primitive_id)
            rows.append({"primitiveId": primitive_id, "state": dict(state)})
        flat[key] = rows
    sheets = [
        row["primitiveId"] for row in flat["components"]
        if str(row["state"].get("ComponentType") or "") == "sheet"
    ]
    available: dict[str, bool] = {
        key: True for key in OFFICIAL_GEOMETRY_SECTIONS.values()
    }
    available["bboxes"] = False
    flat["bboxes"] = {}
    flat["meta"] = {"available": available, "sheets": sheets}
    return flat, None


class LcedaApplier:
    """One explicit session, one expected project/page, one closed action map.

    The page UUID is fixed here, not passed per call: every page-scoped snippet
    compares against it, so a caller cannot redirect a write to another tab
    without constructing a different applier.
    """

    def __init__(
        self,
        cli_path: str | Path,
        session: str,
        *,
        expected_project_uuid: str,
        expected_page_uuid: str,
        runner: Runner | None = None,
        timeout_ms: int = 60_000,
    ) -> None:
        if not isinstance(cli_path, (str, Path)) or not str(cli_path).strip():
            raise LcedaApplyError("INVALID_CLI", "cli_path is required")
        if not isinstance(session, str) or not session or session != session.strip():
            raise LcedaApplyError(
                "INVALID_SESSION", "session must be non-blank without surrounding whitespace",
            )
        if not isinstance(timeout_ms, int) or isinstance(timeout_ms, bool) or not (
            1 <= timeout_ms <= 86_400_000
        ):
            raise LcedaApplyError("INVALID_TIMEOUT", "timeout_ms must be 1..86400000")
        self.cli_path = str(cli_path)
        self.session = session
        self.expected_project_uuid = _uuid(expected_project_uuid, "expected_project_uuid")
        self.expected_page_uuid = _uuid(expected_page_uuid, "expected_page_uuid")
        self.runner = runner or subprocess_runner
        self.timeout_ms = timeout_ms
        self.receipts: list[dict[str, Any]] = []

    # ------------------------------------------------------------------ one call

    def call(self, action: str, params: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Run one closed action and return its receipt.

        A refusal *before* the spawn raises; everything that happened after the
        spawn — including a timeout — is a receipt, because a receipt is the only
        honest way to say "this may have written something".
        """
        values = validate_params(action, {} if params is None else params)
        page_uuid = self.expected_page_uuid if action in PAGE_SCOPED else None
        source = build_source(
            action, values,
            expected_project_uuid=self.expected_project_uuid,
            expected_page_uuid=page_uuid,
        )
        argv = _argv(self.cli_path, self.session, source, self.timeout_ms)
        receipt: dict[str, Any] = {
            "schema": SCHEMA,
            "action": action,
            "risk": RISK[action],
            "expected": {
                "projectUuid": self.expected_project_uuid,
                "pageUuid": page_uuid,
            },
            "params": dict(values),
            "outcome": "error",
            "wrote": False,
            "payload": None,
            "identity": None,
            "error": None,
            "retry": "not-attempted",
            "invocation": {
                "session": self.session,
                "timeoutMs": self.timeout_ms,
                "sourceSha256": _digest(source),
                "argv": list(argv),
                "attempted": False,
            },
            "transport": {"returncode": None, "stdout": None, "stderr": None},
        }
        self.receipts.append(receipt)
        receipt["invocation"]["attempted"] = True
        try:
            completed = self.runner(argv, self.timeout_ms / 1000.0)
        except subprocess.TimeoutExpired as exc:
            receipt["transport"]["stdout"] = _captured(exc.output)
            receipt["transport"]["stderr"] = _captured(exc.stderr)
            receipt["outcome"] = "unknown"
            receipt["wrote"] = None
            receipt["error"] = {
                "code": "REQUEST_TIMEOUT",
                "message": (
                    "official CLI invoke timed out; whether this action wrote anything is "
                    "unknown — do not retry blind"
                ),
            }
            return receipt
        except OSError as exc:
            receipt["error"] = {
                "code": "PROCESS_ERROR", "message": f"could not start official CLI: {exc}",
            }
            return receipt
        except Exception as exc:  # noqa: BLE001 - an injected runner/transport is disclosed
            # The runner is a public injection point, and a transport can die *after*
            # the snippet started: "the process threw" is not "nothing was written".
            # A write is therefore unknown (``wrote`` is None), never False; a read or
            # a focus switch wrote nothing and stays an error.
            if RISK[action] == "write":
                receipt["outcome"] = "unknown"
                receipt["wrote"] = None
                message = (
                    f"official CLI runner failed: {exc}; whether this action wrote "
                    "anything is unknown — do not retry blind"
                )
            else:
                message = f"official CLI runner failed: {exc}"
            receipt["error"] = {"code": "RUNNER_ERROR", "message": message}
            return receipt

        stdout = getattr(completed, "stdout", "")
        receipt["transport"]["returncode"] = getattr(completed, "returncode", 0)
        receipt["transport"]["stdout"] = _captured(stdout)
        receipt["transport"]["stderr"] = _captured(getattr(completed, "stderr", ""))

        try:
            envelope = _decode_stdout(_captured(stdout))
        except LcedaCliAdapterError as exc:
            receipt["error"] = {"code": "INVALID_ENVELOPE", "message": str(exc)}
            receipt["wrote"] = None if RISK[action] == "write" else False
            return receipt
        if envelope.get("ok") is not True:
            error = envelope.get("error")
            if isinstance(error, Mapping):
                code = str(error.get("code") or "CLI_ERROR")
                message = str(error.get("message") or "official CLI returned ok=false")
            else:
                code, message = "CLI_ERROR", "official CLI returned ok=false without an error"
            receipt["error"] = {"code": code, "message": message}
            receipt["outcome"] = "error"
            receipt["wrote"] = None if RISK[action] == "write" else False
            return receipt
        if receipt["transport"]["returncode"] not in (0, None):
            receipt["error"] = {
                "code": "PROCESS_ERROR",
                "message": f"official CLI exited with code {receipt['transport']['returncode']}",
            }
            receipt["wrote"] = None if RISK[action] == "write" else False
            return receipt
        value = envelope.get("value")
        if not isinstance(value, Mapping):
            receipt["error"] = {
                "code": "INVALID_RESULT", "message": "official CLI ok=true carried no value object",
            }
            receipt["wrote"] = None if RISK[action] == "write" else False
            return receipt

        identity = value.get("identity")
        receipt["identity"] = dict(identity) if isinstance(identity, Mapping) else None
        refusal = value.get("refusal")
        if isinstance(refusal, Mapping):
            receipt["outcome"] = "refused"
            receipt["wrote"] = False
            receipt["error"] = {
                "code": str(refusal.get("code") or "REFUSED"),
                "message": str(refusal.get("message") or "the snippet refused before writing"),
                "detail": refusal.get("detail"),
            }
            return receipt

        problem = self._identity_problem(action, identity)
        if problem is not None:
            # A write whose host identity does not name the authorised page is not
            # a success and not a refusal either: something may have landed on a
            # page this call cannot identify, so ``wrote`` stays unknown.  A read
            # (or a focus switch) wrote nothing and is simply an error.
            receipt["outcome"] = "unknown" if RISK[action] == "write" else "error"
            receipt["wrote"] = None if RISK[action] == "write" else False
            receipt["error"] = problem
            return receipt

        payload = value.get("payload")
        receipt["payload"] = payload if isinstance(payload, Mapping) else None
        return self._settle(receipt, action)

    def _identity_problem(self, action: str, identity: Any) -> dict[str, Any] | None:
        """Compare the host's *returned* identity with the authorisation.

        The snippet's own guard refuses before a write, but a receipt must not
        depend on the snippet having run: a host that answers ``ok`` with a
        contradicting — or absent — identity is exactly the case where "wrote" is
        not provable.  The scope is the action's own:

        * ``PAGE_SCOPED`` must name the authorised project **and** page, and the
          document type the page guard demands (a schematic);
        * ``PROJECT_SCOPED`` must name the authorised project — ``sch.doc.new``
          reports a page that does not exist yet, so no page identity exists to
          compare;
        * ``FOCUS`` (``doc.open``) requires the project only: the page it opens is
          by definition not the page the identity was read from, and `_settle`
          checks the host's own post-open answer instead.
        """
        expected: dict[str, Any] = {"projectUuid": self.expected_project_uuid}
        if action in PAGE_SCOPED:
            expected["pageUuid"] = self.expected_page_uuid
            expected["documentType"] = SCHEMATIC_DOCUMENT_TYPE
        if not isinstance(identity, Mapping):
            return {
                "code": "IDENTITY_UNREADABLE",
                "message": "official CLI returned no identity object; whether this action "
                           "touched the authorised project/page cannot be stated",
                "detail": {"expected": expected},
            }
        for field, want in expected.items():
            actual = identity.get(field)
            if field == "documentType":
                if isinstance(actual, bool) or not isinstance(actual, int):
                    return {
                        "code": "IDENTITY_UNREADABLE",
                        "message": f"host identity carries no readable {field}; the focused "
                                   "document cannot be confirmed as the schematic page",
                        "detail": {"field": field, "expected": expected},
                    }
            elif not (isinstance(actual, str) and actual):
                return {
                    "code": "IDENTITY_UNREADABLE",
                    "message": f"host identity carries no {field}; the authorised target "
                               "cannot be confirmed",
                    "detail": {"field": field, "expected": expected},
                }
            if actual != want:
                return {
                    "code": "TARGET_MISMATCH",
                    "message": f"official CLI returned a different {field}; this action ran "
                               "against something other than the authorised target",
                    "detail": {"field": field, "expected": want, "actual": actual},
                }
        return None

    def _settle(self, receipt: dict[str, Any], action: str) -> dict[str, Any]:
        """Turn the host's own answer into ``outcome``/``wrote`` without guessing."""
        payload = receipt["payload"] or {}
        write_error = payload.get("writeError")
        if isinstance(write_error, Mapping):
            receipt["outcome"] = "unknown"
            receipt["wrote"] = None
            receipt["error"] = {
                "code": str(write_error.get("code") or "WRITE_UNCONFIRMED"),
                "message": str(write_error.get("message") or "the write is unconfirmed"),
                "detail": write_error.get("detail"),
            }
            return receipt

        if action == ACTION_DOC_SAVE:
            saved = payload.get("saved")
            receipt["outcome"] = "ok" if saved is True else "unknown"
            receipt["wrote"] = True if saved is True else (False if saved is False else None)
            if saved is False:
                receipt["outcome"] = "refused"
                receipt["error"] = {
                    "code": "SAVE_REFUSED",
                    "message": "sch_Document.save() answered false; the project is not saved",
                }
            elif saved is not True:
                receipt["error"] = {
                    "code": "SAVE_UNKNOWN",
                    "message": "sch_Document.save() did not answer a boolean; the project's "
                               "persisted state is unknown",
                }
            return receipt

        if action == ACTION_DOC_NEW:
            page_uuid = payload.get("pageUuid")
            receipt["outcome"] = "ok"
            receipt["wrote"] = True
            if not page_uuid:
                receipt["outcome"] = "unknown"
                receipt["wrote"] = None
            elif payload.get("focused") is not True:
                receipt["outcome"] = "unknown"
                receipt["error"] = {
                    "code": "FOCUS_UNCONFIRMED",
                    "message": f"page {page_uuid} was created but could not be focused; "
                               "do not draw on it until the focus is re-read",
                    "detail": {"pageUuid": page_uuid},
                }
            return receipt

        if action == ACTION_DOC_OPEN:
            # The focus this action is *for* is only confirmed by the host: the page
            # it says it left focused must be the page the caller asked to open, and
            # the payload must echo that same page.  "some page got focused" is not
            # a successful open of the authorised one.
            requested = str((receipt.get("params") or {}).get("pageUuid") or "")
            opened = payload.get("pageUuid")
            confirmed = (
                payload.get("focused") is True
                and isinstance(opened, str)
                and opened == requested
            )
            receipt["outcome"] = "ok" if confirmed else "unknown"
            receipt["wrote"] = False
            if not confirmed:
                receipt["error"] = {
                    "code": "FOCUS_UNCONFIRMED",
                    "message": "openDocument did not leave the requested page focused",
                    "detail": {
                        "pageUuid": opened, "requested": requested,
                        "focused": payload.get("focused"),
                    },
                }
            return receipt

        if action in WRITE_ACTIONS:
            uuid = payload.get("uuid")
            receipt["outcome"] = "ok" if uuid else "unknown"
            receipt["wrote"] = True if uuid else None
            if not uuid:
                receipt["error"] = {
                    "code": "ID_UNCONFIRMED",
                    "message": "the host accepted the call but returned no primitive id; "
                               "whether it landed is unknown",
                }
            return receipt

        receipt["outcome"] = "ok"
        receipt["wrote"] = False
        return receipt

    # ---------------------------------------------------------------- the plan

    def execute_plan(
        self,
        plan: ChangePlan | str | Path,
        *,
        save: bool = False,
        labels: Sequence[Mapping[str, Any]] = (),
    ) -> dict[str, Any]:
        """Land one ``draw-module`` ChangePlan: parts, pin read-back, wires, flags.

        ``labels`` is the only optional input: the existing plan has no label row
        (029 measured ``sch.place_netlabel`` unusable on the bridge host and the
        plan carries a net name on its wire instead), so a caller that wants an
        explicit pin-tip label passes ``{"net", "x", "y"}`` rows.  It is validated
        here and placed **after** the flags, never instead of a wire.

        A pin read-back that disagrees with ``part.x + dx`` / ``part.y + dy`` stops
        the run before the first wire; the report says which part and pin.
        """
        loaded = self._load_plan(plan)
        parts, wires, flags = self._check_plan(loaded)
        checked_labels = self._check_labels(labels, flags)
        self._verify_baseline(loaded)

        report: dict[str, Any] = {
            "schema": SCHEMA,
            "kind": loaded.change.kind,
            "planSha256": _plan_digest(loaded),
            "expected": {
                "projectUuid": self.expected_project_uuid,
                "pageUuid": self.expected_page_uuid,
            },
            "outcome": "ok",
            "stopped": None,
            "stages": [],
            "save": {"requested": bool(save), "performed": False},
            "receipts": [],
            "verification": {
                "parts": len(parts), "wires": len(wires), "flags": len(flags),
                "labels": len(checked_labels),
                "pins": [],
                "basis": "host-returned primitive ids and a pin read-back; netlist/render "
                         "acceptance is a separate read",
            },
        }

        def stage(name: str, rows: Sequence[dict[str, Any]]) -> None:
            report["stages"].append({
                "stage": name,
                "count": len(rows),
                "outcomes": [row["outcome"] for row in rows],
            })

        # 1. parts ---------------------------------------------------------
        placed: dict[str, dict[str, Any]] = {}
        part_receipts: list[dict[str, Any]] = []
        for part in parts:
            receipt = self.call(ACTION_PLACE_COMPONENT, self._component_params(part))
            part_receipts.append(receipt)
            if receipt["outcome"] != "ok" or not (receipt["payload"] or {}).get("uuid"):
                return self._stop(
                    report, "parts", part_receipts,
                    f"part {part.designator or part.spec_id!r} did not land",
                    receipt["error"], detail={"specId": part.spec_id},
                )
            placed[part.spec_id] = receipt["payload"]
        stage("parts", part_receipts)

        # 2. pin read-back -------------------------------------------------
        pin_rows: list[dict[str, Any]] = []
        pin_receipts: list[dict[str, Any]] = []
        for part in parts:
            primitive_id = (placed[part.spec_id] or {}).get("uuid")
            receipt = self.call(ACTION_COMPONENT_PINS, {"primitiveId": str(primitive_id)})
            pin_receipts.append(receipt)
            if receipt["outcome"] != "ok":
                return self._stop(
                    report, "pin-readback", part_receipts + pin_receipts,
                    f"pins of {part.designator or part.spec_id!r} could not be read back",
                    receipt["error"], detail={"specId": part.spec_id},
                )
            rows = (receipt["payload"] or {}).get("pins")
            checked, problem = _compare_pins(part, rows)
            report["verification"]["pins"].append(checked)
            if problem:
                return self._stop(
                    report, "pin-readback", part_receipts + pin_receipts,
                    f"pin read-back of {part.designator or part.spec_id!r} disagrees with the "
                    f"plan: {problem}",
                    {"code": "PIN_MISMATCH", "message": problem},
                    detail={"specId": part.spec_id, "designator": part.designator},
                )
        stage("pin-readback", pin_receipts)

        # 3. wires ---------------------------------------------------------
        wire_receipts: list[dict[str, Any]] = []
        for wire in wires:
            receipt = self.call(ACTION_PLACE_WIRE, {
                "points": _flatten(wire.points), "net": wire.net,
            })
            wire_receipts.append(receipt)
            if receipt["outcome"] != "ok":
                return self._stop(
                    report, "wires", part_receipts + pin_receipts + wire_receipts,
                    f"wire {wire.net!r} at {list(wire.points)} did not land",
                    receipt["error"],
                )
        stage("wires", wire_receipts)

        # 4. flags ---------------------------------------------------------
        flag_receipts: list[dict[str, Any]] = []
        for flag in flags:
            receipt = self.call(ACTION_PLACE_POWER, self._flag_params(flag))
            flag_receipts.append(receipt)
            if receipt["outcome"] != "ok":
                return self._stop(
                    report, "flags", part_receipts + pin_receipts + wire_receipts
                    + flag_receipts,
                    f"{flag.kind} flag for {flag.net!r} did not land",
                    receipt["error"],
                )
        stage("flags", flag_receipts)

        # 5. labels (explicit, optional) -----------------------------------
        label_receipts: list[dict[str, Any]] = []
        for label in checked_labels:
            receipt = self.call(ACTION_PLACE_NETLABEL, dict(label))
            label_receipts.append(receipt)
            if receipt["outcome"] != "ok":
                return self._stop(
                    report, "labels", part_receipts + pin_receipts + wire_receipts
                    + flag_receipts + label_receipts,
                    f"net label {label['net']!r} did not land", receipt["error"],
                )
        stage("labels", label_receipts)

        # 6. save — opt-in only --------------------------------------------
        if save:
            receipt = self.call(ACTION_DOC_SAVE, {})
            report["save"] = {
                "requested": True,
                "performed": receipt["outcome"] == "ok",
                "receipt": receipt,
            }
            if receipt["outcome"] != "ok":
                return self._stop(
                    report, "save",
                    part_receipts + pin_receipts + wire_receipts + flag_receipts
                    + label_receipts + [receipt],
                    "sch.doc.save did not confirm a save", receipt["error"],
                )
        else:
            report["save"] = {
                "requested": False,
                "performed": False,
                "reason": "the caller did not ask to save; sch.doc.save was never called",
            }
        report["receipts"] = [
            *part_receipts, *pin_receipts, *wire_receipts, *flag_receipts, *label_receipts,
        ]
        if (report["save"].get("receipt")):
            report["receipts"].append(report["save"]["receipt"])
        return report

    # ------------------------------------------------------------- internals

    def _load_plan(self, plan: ChangePlan | str | Path) -> ChangePlan:
        if isinstance(plan, ChangePlan):
            loaded = plan
        elif isinstance(plan, (str, Path)):
            try:
                loaded = ChangePlan.load(plan)
            except (ChangePlanError, OSError, ValueError) as exc:
                raise LcedaPlanError(
                    "INVALID_PLAN", f"could not read the ChangePlan: {exc}",
                ) from exc
        else:
            raise LcedaPlanError(
                "INVALID_PLAN", f"plan must be a ChangePlan or a path, got {type(plan).__name__}",
            )
        if loaded.change.kind != DRAW_MODULE_KIND:
            raise LcedaPlanError(
                "UNSUPPORTED_PLAN_KIND",
                f"execute_plan lands only a {DRAW_MODULE_KIND!r} plan, got "
                f"{loaded.change.kind!r}",
                kind=loaded.change.kind,
            )
        if not loaded.change.draw_parts:
            raise LcedaPlanError("INVALID_PLAN", "the plan places no parts")
        if loaded.change.attribute_moves:
            raise LcedaApplyNotImplemented(
                "NOT_IMPLEMENTED",
                "the plan carries attribute moves (sch.move_attribute); this batch lands "
                "creation only — place the parts and wires, then move attributes separately",
                count=len(loaded.change.attribute_moves),
            )
        # A plan states a value **write** with a non-empty ``valueKey`` (055 G2) or
        # an explicit ``valueVisible=False`` (532).  Neither is carried by this
        # transport: dropping them silently would leave the editor showing a value
        # the plan never claimed — so the plan is refused before any process exists.
        # Both defaults are the "no claim" document (``valueKey=""``,
        # ``valueVisible=True``), which is what every pre-055 plan carries, so an
        # old plan keeps landing.
        value_claims = [
            part for part in loaded.change.draw_parts
            if part.value_key or part.value_visible is not True
        ]
        if value_claims:
            raise LcedaApplyNotImplemented(
                "NOT_IMPLEMENTED",
                "the plan states a value write (valueKey/valueVisible) this official-CLI "
                "transport does not carry: it places parts, wires and flags only, so the "
                "value would be silently dropped — write the value through the apply path "
                "that implements it, or clear valueKey/valueVisible to place parts only",
                designators=[part.designator for part in value_claims],
                valueKeys=[part.value_key for part in value_claims],
                valueVisible=[part.value_visible for part in value_claims],
                count=len(value_claims),
            )
        plan_page = loaded.change.draw_baseline.page_uuid
        if plan_page and plan_page != self.expected_page_uuid:
            raise LcedaPlanError(
                "PAGE_MISMATCH",
                f"the plan was built for page {plan_page}, not the authorised page "
                f"{self.expected_page_uuid}",
                planPage=plan_page, expectedPage=self.expected_page_uuid,
            )
        return loaded

    def _verify_baseline(self, plan: ChangePlan) -> None:
        """Read the page and prove it is the one the plan recorded — before any write.

        The plan's ``draw_baseline`` is 054 C5's guard: a page somebody edited after
        the plan was made has to be caught **before** the first part is placed. An
        empty baseline is the documented offline fact (no claim, so nothing to
        compare); any census/digest claim pays for the read, and the comparison itself
        is ``drawapply.guard_problems`` — the function ``draw apply`` runs, never a
        second census written here.

        Every way of being unable to prove the page — the geometry read failing, a
        dump this transport cannot hand to the census, a digest that disagrees —
        refuses with zero writes: an unverified plan must not land.
        """
        baseline = plan.change.draw_baseline
        declared = bool(
            baseline.digest or baseline.components or baseline.wire_count
            or baseline.netflag_count or baseline.netlabel_count
            or baseline.unnumbered_count or baseline.pin_count
        )
        if not declared:
            return
        receipt = self.call(ACTION_GEOMETRY, {})
        if receipt["outcome"] != "ok":
            raise LcedaPlanError(
                "UNVERIFIED_BASELINE",
                "the page's geometry could not be read, so the plan's recorded baseline "
                "cannot be compared; nothing was written",
                error=receipt["error"],
            )
        if not baseline.digest:
            raise LcedaPlanError(
                "UNVERIFIED_BASELINE",
                "the plan records a page census but no digest, so there is nothing to "
                "compare the page with; an unverifiable baseline must not land",
                components=list(baseline.components),
            )
        geometry = receipt["payload"]
        if isinstance(geometry, Mapping) and isinstance(geometry.get("sections"), Mapping):
            # The transport's own snippet answers `sections`; project it onto the
            # flat dump the census consumes. A section that failed, is absent or
            # is malformed is unknown — never an empty page.
            projected, projection = _project_official_sections(
                geometry, self.expected_page_uuid,
            )
            if projection is not None:
                raise LcedaPlanError(
                    "UNVERIFIED_BASELINE", projection,
                    pageUuid=self.expected_page_uuid,
                )
            geometry = projected
        shape = _geometry_shape_problem(geometry)
        if shape is not None:
            raise LcedaPlanError(
                "UNVERIFIED_BASELINE", shape, pageUuid=self.expected_page_uuid,
            )
        from . import drawapply

        problems = drawapply.guard_problems(
            plan, page_uuid=self.expected_page_uuid, geometry=geometry,
        )
        if problems:
            raise LcedaPlanError(
                "UNVERIFIED_BASELINE",
                "the page is not the one this plan recorded: " + "；".join(problems),
                problems=list(problems),
            )

    def _check_plan(
        self, plan: ChangePlan,
    ) -> tuple[list[PlanDrawPart], list[PlanDrawWire], list[PlanDrawFlag]]:
        spec_ids = {part.spec_id for part in plan.change.draw_parts}
        designators = [part.designator for part in plan.change.draw_parts if part.designator]
        if len(designators) != len(set(designators)):
            raise LcedaPlanError("INVALID_PLAN", "two planned parts share one designator")
        for part in plan.change.draw_parts:
            if not part.spec_id:
                raise LcedaPlanError("INVALID_PLAN", "a planned part carries no spec_id")
            if not part.designator:
                raise LcedaPlanError(
                    "INVALID_PLAN",
                    f"part {part.spec_id!r} carries no designator; a placed part without one "
                    "cannot be read back by name",
                )
            if not part.pins:
                raise LcedaPlanError(
                    "INVALID_PLAN",
                    f"part {part.designator!r} states no pin geometry, so no read-back is "
                    "possible",
                )
            if not (part.device_uuid and part.library_uuid) and not part.lcsc:
                raise LcedaPlanError(
                    "INVALID_PLAN",
                    f"part {part.designator!r} names no library device (deviceUuid+libraryUuid "
                    "or lcsc)",
                )
            _plan_number(part.x, f"part {part.designator!r} x")
            _plan_number(part.y, f"part {part.designator!r} y")
            _plan_number(part.rotation, f"part {part.designator!r} rotation")
            for pin in part.pins:
                _plan_number(pin.dx, f"part {part.designator!r} pin {pin.number} dx")
                _plan_number(pin.dy, f"part {part.designator!r} pin {pin.number} dy")
        if len(spec_ids) != len(plan.change.draw_parts):
            raise LcedaPlanError(
                "INVALID_PLAN",
                "two planned parts share one spec_id; a placed part is read back by that "
                "id, so one of them would land without ever being verified",
            )
        for wire in plan.change.draw_wires:
            if len(wire.points) < 2:
                raise LcedaPlanError(
                    "INVALID_PLAN", f"wire {wire.net!r} carries fewer than two points",
                )
            for index, point in enumerate(wire.points):
                if not isinstance(point, (tuple, list)) or len(point) != 2:
                    raise LcedaPlanError(
                        "INVALID_PLAN",
                        f"wire {wire.net!r} point {index} is not one (x, y) pair",
                    )
                _plan_number(point[0], f"wire {wire.net!r} point {index} x")
                _plan_number(point[1], f"wire {wire.net!r} point {index} y")
            if wire.from_pin and _spec_id_of(wire.from_pin) not in spec_ids:
                raise LcedaPlanError(
                    "INVALID_PLAN",
                    f"wire {wire.net!r} starts at {wire.from_pin!r}, which this plan does not "
                    "place",
                    pin=wire.from_pin,
                )
        for flag in plan.change.draw_flags:
            if flag.kind not in NET_FLAG_KINDS:
                raise LcedaPlanError(
                    "INVALID_PLAN",
                    f"flag {flag.net!r} states kind {flag.kind!r}, not one of "
                    f"{sorted(NET_FLAG_KINDS)}",
                )
            if not flag.net:
                raise LcedaPlanError("INVALID_PLAN", "a planned flag names no net")
            _plan_number(flag.x, f"flag for {flag.net!r} x")
            _plan_number(flag.y, f"flag for {flag.net!r} y")
            _plan_number(flag.rotation, f"flag for {flag.net!r} rotation")
            if not flag.on_pin:
                raise LcedaPlanError(
                    "INVALID_PLAN", f"flag for {flag.net!r} does not say which pin it sits on",
                )
            if _spec_id_of(flag.on_pin) not in spec_ids:
                raise LcedaPlanError(
                    "INVALID_PLAN",
                    f"flag for {flag.net!r} sits on {flag.on_pin!r}, which this plan does not "
                    "place",
                    pin=flag.on_pin,
                )
        return (
            list(plan.change.draw_parts),
            list(plan.change.draw_wires),
            list(plan.change.draw_flags),
        )

    def _check_labels(
        self, labels: Sequence[Mapping[str, Any]], flags: Sequence[PlanDrawFlag],
    ) -> list[dict[str, Any]]:
        """Validate the optional labels *and* keep them off rails.

        A ground or supply rail is a net flag, never a net label (the drawing red
        line): the label would be a second name welded onto the same net, and on a
        real host a ``GND`` label has the same name as the ground net. The rail
        judgement is not re-made here — ``core.model.is_ground_net`` is the one place
        a name is called ground — and the plan's own flags say which nets are
        already claimed as rails.
        """
        if isinstance(labels, (str, bytes)) or not isinstance(labels, Sequence):
            raise LcedaPlanError("INVALID_PLAN", "labels must be a sequence of mappings")
        flagged = {flag.net for flag in flags}
        rows: list[dict[str, Any]] = []
        for index, label in enumerate(labels):
            if not isinstance(label, Mapping):
                raise LcedaPlanError("INVALID_PLAN", f"labels[{index}] is not a mapping")
            row = validate_params(ACTION_PLACE_NETLABEL, label)
            if is_ground_net(row["net"]):
                raise LcedaPlanError(
                    "INVALID_PLAN",
                    f"labels[{index}] names ground net {row['net']!r}; a ground rail is a "
                    "net flag, never a net label",
                )
            if row["net"] in flagged:
                raise LcedaPlanError(
                    "INVALID_PLAN",
                    f"labels[{index}] names {row['net']!r}, which this plan already places "
                    "as a net flag; a label beside its own flag is a second name for one rail",
                )
            rows.append(row)
        return rows

    def _component_params(self, part: PlanDrawPart) -> dict[str, Any]:
        params: dict[str, Any] = {
            "x": float(part.x), "y": float(part.y),
            "rotation": float(part.rotation), "mirror": bool(part.mirror),
            "designator": part.designator,
        }
        if part.device_uuid and part.library_uuid:
            params["deviceUuid"] = part.device_uuid
            params["libraryUuid"] = part.library_uuid
        else:
            params["lcsc"] = part.lcsc
        return params

    def _flag_params(self, flag: PlanDrawFlag) -> dict[str, Any]:
        return {
            "kind": flag.kind,
            "net": flag.net,
            "x": float(flag.x),
            "y": float(flag.y),
            "rotation": float(flag.rotation),
            "mirror": False,
        }

    def _stop(
        self,
        report: dict[str, Any],
        stage_name: str,
        receipts: Sequence[dict[str, Any]],
        reason: str,
        error: Mapping[str, Any] | None,
        *,
        detail: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        report["outcome"] = "stopped"
        report["receipts"] = list(receipts)
        report["stopped"] = {
            "stage": stage_name,
            "reason": reason,
            "error": dict(error) if isinstance(error, Mapping) else None,
            "detail": dict(detail or {}),
        }
        return report


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)


def _plan_digest(plan: ChangePlan) -> str:
    """The canonical plan digest; a plan JSON cannot hold is INVALID_PLAN."""
    try:
        return _digest(_canonical(plan.to_jsonable()))
    except (TypeError, ValueError) as exc:
        raise LcedaPlanError(
            "INVALID_PLAN",
            "the plan cannot be encoded as canonical JSON "
            f"({exc}); a plan carrying NaN/Infinity is not executable",
        ) from exc


def _captured(value: Any) -> str | None:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, str):
        return value
    return None


def _flatten(points: Sequence[tuple[float, float]]) -> list[float]:
    flat: list[float] = []
    for x, y in points:
        flat.extend((float(x), float(y)))
    return flat


def _spec_id_of(pin: str) -> str:
    return pin.rsplit(".", 1)[0] if "." in pin else pin


def _pin_number(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _compare_pins(
    part: PlanDrawPart, rows: Any,
) -> tuple[dict[str, Any], str | None]:
    """Compare one part's read-back pin rows with the plan's own expectation.

    The returned set has to *be* the planned set.  A row count that disagrees, a
    pin number returned twice, a number the plan does not place, a row that is not
    an object or a row with no number all leave the read-back unable to say which
    planned pin is which — that is a `PIN_MISMATCH`, never a subset check that
    happens to find the planned pins among extras.  Coordinates are compared only
    when they are finite: ``NaN``/``inf`` are not "within tolerance", they are a
    value the host could not state.
    """
    checked: dict[str, Any] = {
        "specId": part.spec_id,
        "designator": part.designator,
        "planned": len(part.pins),
        "returned": len(rows) if isinstance(rows, list) else 0,
        "maxDelta": None,
        "pins": [],
    }
    if not isinstance(rows, list):
        return checked, "the pin read-back carried no pin list"
    by_number: dict[str, Mapping[str, Any]] = {}
    duplicates: list[str] = []
    for index, candidate in enumerate(rows):
        if not isinstance(candidate, Mapping):
            return checked, (
                f"pin read-back row {index} is not an object; the returned pin identity "
                "cannot be established"
            )
        number = _pin_number(candidate.get("PinNumber"))
        if not number:
            return checked, (
                f"pin read-back row {index} carries no pin number; the returned pin "
                "identity cannot be established"
            )
        if number in by_number:
            duplicates.append(number)
            continue
        by_number[number] = candidate
    planned_numbers = [str(pin.number) for pin in part.pins]
    planned_set = set(planned_numbers)
    if len(rows) != len(planned_numbers):
        return checked, (
            f"sch.component_pins returned {len(rows)} pins for {len(planned_numbers)} "
            "planned pins; the read-back identity is incomplete"
        )
    if duplicates:
        return checked, (
            f"pin(s) {sorted(set(duplicates))} came back more than once; the read-back "
            "identity is incomplete"
        )
    unexpected = sorted(set(by_number) - planned_set)
    if unexpected:
        return checked, (
            f"pin(s) {unexpected} came back but the plan does not place them; the "
            "read-back identity is incomplete"
        )
    missing = sorted(planned_set - set(by_number))
    if missing:
        return checked, f"pin(s) {missing} were not returned by sch.component_pins"
    deltas: list[float] = []
    for pin in part.pins:
        number = str(pin.number)
        row = by_number[number]
        actual_x = row.get("X")
        actual_y = row.get("Y")
        if not isinstance(actual_x, (int, float)) or isinstance(actual_x, bool) or not isinstance(
            actual_y, (int, float)
        ) or isinstance(actual_y, bool):
            checked["pins"].append({"pin": number, "found": True, "readable": False})
            return checked, f"pin {pin.number} came back without readable coordinates"
        actual_xf = float(actual_x)
        actual_yf = float(actual_y)
        expected_x = float(part.x) + pin.dx
        expected_y = float(part.y) + pin.dy
        if not (math.isfinite(actual_xf) and math.isfinite(actual_yf)):
            checked["pins"].append({
                "pin": number, "found": True, "readable": False, "nonFinite": True,
                "actual": [actual_xf, actual_yf],
            })
            return checked, (
                f"pin {pin.number} came back at a non-finite coordinate "
                f"({actual_xf!r}, {actual_yf!r}); a value the host could not state is not "
                "a placement"
            )
        if not (math.isfinite(expected_x) and math.isfinite(expected_y)):
            checked["pins"].append({
                "pin": number, "found": True, "expectedNonFinite": True,
                "expected": [expected_x, expected_y],
            })
            return checked, (
                f"the plan's expected coordinate for pin {pin.number} is not finite "
                f"({expected_x!r}, {expected_y!r}); there is nothing to compare against"
            )
        delta = max(abs(actual_xf - expected_x), abs(actual_yf - expected_y))
        if not math.isfinite(delta):
            checked["pins"].append({"pin": number, "found": True, "deltaNonFinite": True})
            return checked, f"pin {pin.number} delta is not a finite distance"
        deltas.append(delta)
        checked["pins"].append({
            "pin": number, "found": True,
            "expected": [expected_x, expected_y],
            "actual": [actual_xf, actual_yf],
            "delta": delta,
        })
        if delta > PIN_TOLERANCE:
            checked["maxDelta"] = max(deltas)
            return checked, (
                f"pin {pin.number} read back at ({actual_xf}, {actual_yf}), the plan "
                f"expects ({expected_x}, {expected_y}) — delta {delta} > {PIN_TOLERANCE}"
            )
    checked["maxDelta"] = max(deltas) if deltas else None
    return checked, None


__all__ = [
    "ACTION_COMPONENT_PINS",
    "ACTION_DOC_LIST",
    "ACTION_DOC_NEW",
    "ACTION_DOC_OPEN",
    "ACTION_DOC_SAVE",
    "ACTION_GEOMETRY",
    "ACTION_PLACE_COMPONENT",
    "ACTION_PLACE_NETLABEL",
    "ACTION_PLACE_POWER",
    "ACTION_PLACE_WIRE",
    "ACTION_READBACK",
    "ACTIONS",
    "LcedaApplier",
    "LcedaApplyError",
    "LcedaApplyNotImplemented",
    "LcedaPlanError",
    "PIN_TOLERANCE",
    "READ_ACTIONS",
    "RISK",
    "SCHEMA",
    "WRITE_ACTIONS",
    "build_source",
    "validate_params",
]
