from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import Any, Callable, Dict, Protocol, runtime_checkable


@runtime_checkable
class AgentAdapter(Protocol):
    def run_task(self, task_input: dict[str, Any]) -> Dict[str, bytes]:
        ...


@dataclass
class FunctionAdapter:
    fn: Callable[[dict[str, Any]], Dict[str, bytes]]

    def run_task(self, task_input: dict[str, Any]) -> Dict[str, bytes]:
        return self.fn(task_input)


def load_adapter(spec: str) -> AgentAdapter:
    if ":" not in spec:
        raise ValueError("adapter spec must look like 'module.submodule:object_name'")
    module_name, object_name = spec.split(":", 1)
    module = importlib.import_module(module_name)
    target = getattr(module, object_name)

    if isinstance(target, type):
        instance = target()
        if not isinstance(instance, AgentAdapter):
            if not hasattr(instance, "run_task"):
                raise TypeError(f"{spec} does not implement run_task(task_input)")
        return instance

    if callable(target):
        return FunctionAdapter(target)

    raise TypeError(f"{spec} is neither a class nor a callable adapter")

