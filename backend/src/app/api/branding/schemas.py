"""Response of /branding."""

from src.db.models._base import ApiModel


class Branding(ApiModel):
    """The signed-in tenant's name and logo. Logos are data URLs, ready for an <img>.

    `logo_url` is the tenant's own logo (the one Configuration > Branding changes). For HR it is the
    sub company's, and `company_logo_url` is the company's, which the sidebar shows when the sub
    company has none.
    """

    name: str
    logo_url: str | None = None
    company_logo_url: str | None = None
