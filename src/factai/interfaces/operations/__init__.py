"""What the commands do, apart from how they are asked and how they answer."""

from .ask import Answered, Failure, KeyMissing, Model, ModelRefused, ask, model_for
from .findings import NotForFindings, findings
from .naming import (
    FolderNotUnit,
    NamesAmbiguous,
    NoSuchAnchor,
    NoSuchName,
    NoSuchUnit,
    NotADocument,
    NotForMap,
    NotForShow,
    UnitsAmbiguous,
)
from .opening import Opened, opened
from .removal import (
    NotAnObservation,
    ObservationToRemove,
    archive_of,
    gone,
    observation_named,
    observation_to_remove,
    remove,
    remove_observation,
)
from .show import show
from .state_map import state_map
from .status import status
from .why import NotForWhy, why

__all__ = [
    "Answered",
    "Failure",
    "FolderNotUnit",
    "KeyMissing",
    "Model",
    "ModelRefused",
    "NamesAmbiguous",
    "NoSuchAnchor",
    "NoSuchName",
    "NoSuchUnit",
    "NotADocument",
    "NotAnObservation",
    "NotForFindings",
    "NotForMap",
    "NotForShow",
    "NotForWhy",
    "ObservationToRemove",
    "Opened",
    "UnitsAmbiguous",
    "archive_of",
    "ask",
    "findings",
    "gone",
    "model_for",
    "observation_named",
    "observation_to_remove",
    "opened",
    "remove",
    "remove_observation",
    "show",
    "state_map",
    "status",
    "why",
]
