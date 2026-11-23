"""Registry of AMC holdings sources. Automatic downloaders first, then manual-drop AMCs."""

from fundlens.holdings.adapters import dsp, manual, nippon, ppfas
from fundlens.holdings.sources import AmcSource

REGISTRY: dict[str, AmcSource] = {
    source.slug: source for source in [ppfas.SOURCE, nippon.SOURCE, dsp.SOURCE, *manual.SOURCES]
}
