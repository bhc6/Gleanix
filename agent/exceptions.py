# -*- coding: utf-8 -*-
"""Gleanix agent exceptions."""


class BudgetExceededError(Exception):
    """Raised when the run's token budget (or current phase ceiling) is exhausted."""

    def __init__(self, used: int, ceiling: int):
        self.used = used
        self.ceiling = ceiling
        super().__init__(f"Token budget exceeded: used={used}, ceiling={ceiling}")
