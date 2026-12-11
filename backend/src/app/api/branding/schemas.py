"""Response of /branding."""

from src.db.models._base import ApiModel


class Branding(ApiModel):
    """The signed-in tenant's name and logo (`logoUrl` is a path such as /uploads/logos/x.png)."""

    name: str
    logo_url: str | None = None
