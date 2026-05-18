"""
Leads Angel — Automated Silent Investor / Capital-Raising Pipeline
for 1Commerce LLC.

Package initialisation.
"""

from leads_angel.models import Lead, Interaction, PipelineStage
from leads_angel.database import Database
from leads_angel.pipeline import Pipeline

__all__ = ["Lead", "Interaction", "PipelineStage", "Database", "Pipeline"]
