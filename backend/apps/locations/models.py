"""Geographic location models (State and District) for regional alignment."""

from django.db import models


class State(models.Model):
    """Administrative state or union territory."""

    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=16, unique=True, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "locations_states"
        ordering = ["name"]
        verbose_name = "State"
        verbose_name_plural = "States"
        indexes = [
            models.Index(fields=["name"], name="idx_state_name"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.code})" if self.code else self.name


class District(models.Model):
    """Administrative district belonging to a state."""

    state = models.ForeignKey(
        State,
        on_delete=models.PROTECT,
        related_name="districts",
    )
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=20, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "locations_districts"
        ordering = ["state__name", "name"]
        verbose_name = "District"
        verbose_name_plural = "Districts"
        constraints = [
            models.UniqueConstraint(
                fields=["state", "name"],
                name="uq_district_state_name",
            ),
        ]
        indexes = [
            models.Index(fields=["state", "name"], name="idx_district_state_name"),
            models.Index(fields=["name"], name="idx_district_name"),
        ]

    def __str__(self) -> str:
        return f"{self.name}, {self.state.name}"
