"""Trend ajanının MCP sunucusu: tools.py'deki işlevleri Model Context Protocol araçları olarak sunar.

Çalıştırma (stdio; MCP istemcisi bu komutu kendisi başlatır):
    trendpipe mcp --root /yol/trend_analysis

Araçlar:
    list_trend_runs     kayıtlı çalıştırmalar (canlı + örnek)
    get_trend_handoff   ürün kararının sayısal dayanağı (handoff.json) + özet + verinin tazeliği
    get_term_evidence   tek terimin ayrıntılı kanıtı
    refresh_trends      yeni veri çek + analiz et (confirm=false iken yalnızca plan; ağa çıkmaz)

Sunucu ayrı bir süreçtir: ürün eşleştirmenin araçları (ör. search_products) kendi sunucusunda kalır, istemci ikisine de
bağlanır. stdout MCP iletişimine ayrıldığı için loglar stderr'e yazılır.

MCP Python SDK 1.x (FastMCP) ve 2.x (MCPServer) ile çalışır.
"""

from __future__ import annotations

from typing import Any

from . import __version__
from .tools import ToolContext, get_term_evidence, get_trend_handoff, list_trend_runs, refresh_trends

INSTRUCTIONS = (
    "Türkiye giyim trendleri (Google Trends TR ana kaynak; Vikipedi bağlam). Ürün kararı için önce "
    "get_trend_handoff çağırın ve yalnızca usable=true terimleri kullanın; direction='down' terim öne çıkarılmaz. "
    "freshness.stale=true ise refresh_trends önce confirm=false ile planı gösterir, kullanıcı onaylarsa "
    "confirm=true ile çalıştırılır. Sayılar Python hesabıdır; tahmin ya da uydurma değer eklemeyin."
)


def _server_class():
    try:  # MCP Python SDK 2.x
        from mcp.server.mcpserver import MCPServer
        return MCPServer
    except ImportError:  # 1.x
        from mcp.server.fastmcp import FastMCP
        return FastMCP


def _annotations(read_only: bool, open_world: bool):
    try:
        from mcp.types import ToolAnnotations
    except ImportError:  # pragma: no cover - çok eski SDK
        return None
    return ToolAnnotations(readOnlyHint=read_only, destructiveHint=False, idempotentHint=read_only,
                           openWorldHint=open_world)


def build_server(ctx: ToolContext | None = None) -> Any:
    ctx = ctx or ToolContext()
    server = _server_class()("trendpipe", instructions=INSTRUCTIONS)

    def tool(name: str, read_only: bool = True, open_world: bool = False):
        ann = _annotations(read_only, open_world)
        try:
            return server.tool(name=name, annotations=ann) if ann is not None else server.tool(name=name)
        except TypeError:  # annotations parametresi olmayan SDK
            return server.tool(name=name)

    @tool("list_trend_runs")
    def _list_runs(include_samples: bool = True) -> dict:
        """Kayıtlı trend çalıştırmalarını listeler (yeniden eskiye): run_id, köken (live/sample), çekilme zamanı,
        veri/analiz/yorum durumları. 'latest' en yeni canlı çalıştırmadır; yoksa en yeni örnek."""
        return list_trend_runs(ctx, include_samples)

    @tool("get_trend_handoff")
    def _get_trend_handoff(run: str = "latest") -> dict:
        """Türkiye pazarı için terim başına trend kararı (handoff.json, şema trend-handoff/1): kullanılabilirlik,
        yön (up/down/flat), dönemsel ve yıllık % değişim, gerçek arama sorgusu, veri kalitesi, çekinceler; ayrıca
        kısa özet ve verinin tazeliği (freshness.stale). Ürün kararının tek sayısal dayanağı budur."""
        return get_trend_handoff(ctx, run)

    @tool("get_term_evidence")
    def _get_term_evidence(term_id: str, run: str = "latest") -> dict:
        """Tek terimin ayrıntılı kanıtı: Türkiye kararı, ham ortalamalar, t istatistikleri, diğer kaynaklardaki
        satırlar (yalnızca bağlam) ve model yorumunun durumu. term_id örnekleri: palto, kazak, bot, trenckot."""
        return get_term_evidence(ctx, term_id, run)

    @tool("refresh_trends", read_only=False, open_world=True)
    def _refresh_trends(confirm: bool = False, terms: list[str] | None = None) -> dict:
        """Google Trends ve Vikipedi'den yeni veri çeker ve analiz eder (yeni çalıştırma kaydı oluşturur).
        confirm=false (varsayılan) iken ağa çıkmaz, yalnızca planı döndürür; kullanıcı onayından sonra confirm=true
        ile çağırın. Hız sınırında sınırlı tekrar yapar ve durur; 24 saat içindeki sonuçlar önbellekten gelir."""
        return refresh_trends(ctx, confirm, terms)

    return server


def serve(ctx: ToolContext | None = None) -> None:
    build_server(ctx).run("stdio")


__all__ = ["build_server", "serve", "__version__"]
