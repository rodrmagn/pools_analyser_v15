import base64
import html
import json
import os
import re
import unicodedata
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import pandas as pd
import requests
import streamlit as st
import streamlit.components.v1 as components


# ==============================================================================
# 1. MODELO DE DADOS, ENDPOINTS REAIS UNISWAP v3/v4 & CÁLCULOS DE APR
# ==============================================================================

CHAIN_LABELS: Dict[str, str] = {
    "bnb": "BNB",
    "robinhood": "Robinhood",
    "op": "OP",
}

SUPPORTED_CHAINS: List[str] = ["bnb", "robinhood", "op"]
SUPPORTED_VERSIONS: List[str] = ["v3", "v4"]

THEGRAPH_SUBGRAPH_IDS: Dict[str, Dict[str, str]] = {
    "bnb": {
        "v3": "G5MUbSBM7Nsrm9tH2tGQUiFNmnAciuKoSsahPfcuZfsc",
        "v4": "2qQpC8inZPZL4thfNnHgSjFH5HgADN4G192ssHkNea24",
    },
    "op": {
        "v3": "Cghf4LfVqPiFw6fp6Y5X5Ubc8UpmUhSfJL82zwiBFLaj",
        "v4": "6RBtsmGUYfeLeZsQwvazfekLxhP1bx2PE5z1f352522",
    },
    "robinhood": {
        "v3": "",
        "v4": "",
    },
}

PUBLIC_UNISWAP_SUBGRAPHS: Dict[str, Dict[str, List[str]]] = {
    "bnb": {
        "v3": [
            "https://gateway.thegraph.com/api/subgraphs/id/G5MUbSBM7Nsrm9tH2tGQUiFNmnAciuKoSsahPfcuZfsc",
        ],
        "v4": [
            "https://gateway.thegraph.com/api/subgraphs/id/2qQpC8inZPZL4thfNnHgSjFH5HgADN4G192ssHkNea24",
        ],
    },
    "op": {
        "v3": [
            "https://gateway.thegraph.com/api/subgraphs/id/Cghf4LfVqPiFw6fp6Y5X5Ubc8UpmUhSfJL82zwiBFLaj",
        ],
        "v4": [
            "https://gateway.thegraph.com/api/subgraphs/id/6RBtsmGUYfeLeZsQwvazfekLxhP1bx2PE5z1f352522",
        ],
    },
    "robinhood": {
        "v3": [],
        "v4": [],
    },
}

GECKOTERMINAL_CHAIN_SLUGS: Dict[str, str] = {
    "bnb": "bsc",
    "op": "optimism",
    "robinhood": "robinhood-chain",
}

GECKOTERMINAL_UNISWAP_DEX_IDS: Dict[str, List[str]] = {
    "bnb": ["uniswap-v3-bsc", "uniswap-v4-bsc", "uniswap_v3_bsc"],
    "op": ["uniswap-v3-optimism", "uniswap-v4-optimism", "uniswap_v3_optimism"],
    "robinhood": ["uniswap-v3-robinhood", "uniswap-v4-robinhood", "uniswap"],
}

DEXSCREENER_CHAIN_SLUGS: Dict[str, str] = {
    "bnb": "bsc",
    "op": "optimism",
    "robinhood": "robinhood",
}

UNISWAP_EXPLORE_CHAIN_SLUGS: Dict[str, str] = {
    "bnb": "bnb",
    "op": "optimism",
    "robinhood": "robinhood",
}

FIAT_STABLE_TOKENS: Set[str] = {
    "USDC", "USDT", "USDG", "DAI", "FDUSD", "TUSD", "BUSD", "USDP",
    "PYUSD", "EURC", "EURT", "BRLA", "BRZ", "USDE", "FRAX", "LUSD",
}

MEMECOIN_TOKENS: Set[str] = {
    "DOGE", "SHIB", "PEPE", "FLOKI", "BONK", "WIF", "MEME", "BABYDOGE",
    "BOME", "TURBO", "BRETT", "MOG", "POPCAT", "NEIRO", "PNUT", "TRUMP",
    "MELANIA", "FARTCOIN", "GOAT", "SPX", "CHEEMS", "DOGS", "NOT", "CATI",
    "SIMON", "TST", "MUBARAK", "BROCCOLI", "FOUR", "ANDY", "ELON", "KISHU",
}

# Tokens associados a RWA (Ações tokenizadas, ETFs, T-Bills, Commodities e Índices on-chain)
RWA_TOKENS: Set[str] = {
    "NVDA", "AAPL", "TSLA", "MSFT", "AMZN", "GOOGL", "GOOG", "META",
    "NFLX", "AMD", "INTC", "AVGO", "QCOM", "CRM", "ORCL", "PLTR",
    "COIN", "MSTR", "HOOD", "SQ", "PYPL", "UBER", "SHOP", "SNOW",
    "BABA", "TSM", "ARM", "SMCI", "MU", "MRVL", "CSCO", "IBM",
    "JPM", "BAC", "GS", "MS", "V", "MA", "BRK", "BRKB", "WMT",
    "KO", "PEP", "MCD", "NKE", "DIS", "SBUX", "COST", "HD",
    "JNJ", "PFE", "UNH", "LLY", "MRK", "ABBV", "XOM", "CVX",
    "BA", "CAT", "GE", "LMT", "RTX", "GME", "AMC", "RIVN", "LCID",
    "SPY", "QQQ", "IWM", "DIA", "VTI", "VOO", "IVV", "TLT", "SHY",
    "IEF", "AGG", "LQD", "HYG", "GLD", "SLV", "USO", "ARKK", "SOXL", "TQQQ",
    "USDY", "OUSG", "BUIDL", "USTB", "TBILL", "USDM", "STBT", "USYC",
    "WTGXX", "FOBXX", "BENJI", "ONDO", "MKR", "CFG", "SYRUP", "MPL",
    "PAXG", "XAUT", "KAU", "KAG", "GLDX", "SLVX",
}

RWA_BASE_TICKERS_FOR_PREFIXES: Set[str] = {
    "NVDA", "AAPL", "TSLA", "MSFT", "AMZN", "GOOGL", "GOOG", "META",
    "NFLX", "AMD", "INTC", "AVGO", "PLTR", "COIN", "MSTR", "HOOD",
    "SPY", "QQQ", "IWM", "DIA", "VTI", "VOO", "TLT", "GLD", "SLV",
    "BABA", "TSM", "GME", "AMC", "JPM", "V", "MA", "KO", "DIS",
}

HEX_POOL_ADDRESS_REGEX = re.compile(r"^0x[0-9a-fA-F]{1,64}$")
HEX_EMBEDDED_REGEX = re.compile(r"0x[0-9a-fA-F]{3,64}")


@dataclass
class DailyPoolSnapshot:
    date: str          # YYYY-MM-DD
    chain: str         # "bnb" | "robinhood" | "op"
    version: str       # "v3" | "v4"
    pool_id: str       # Endereço/ID hexadecimal REAL on-chain 0x... (42 ou 66 chars)
    pair: str          # ex: "BNB/USDT"
    fee_tier: float    # ex: 0.0005 para 0.05%
    tvl_usd: float
    volume_24h_usd: float
    rel_price: float   # preço de token0 em termos de token1
    active_liq_share: float = 0.25


def sanitize_user_input_text(raw: str) -> str:
    """
    Remove caracteres invisíveis (zero-width space, BOM, soft hyphen, directional marks)
    que o navegador Brave / Chromium frequentemente injeta ao colar ou digitar em inputs.
    """
    if not raw:
        return ""
    cleaned = "".join(
        ch for ch in raw
        if unicodedata.category(ch) not in ("Cf", "Cc") or ch in ("\n", "\r", "\t", " ")
    )
    return cleaned.strip()


def parse_user_pool_addresses(raw_input: str, max_items: int = 5) -> Tuple[List[str], List[str], bool]:
    """
    Extrai e valida endereços hexadecimais (0x...) a partir de entrada livre:
    - Aceita separação por ';', ',', quebra de linha ou espaços;
    - Aceita também URLs completas da Uniswap / DexScreener / Explorers contendo 0x...;
    - Remove caracteres invisíveis do Brave/Chromium.
    Retorna: (enderecos_validos_normalizados, tokens_invalidos, excedeu_limite)
    """
    cleaned = sanitize_user_input_text(raw_input)
    if not cleaned:
        return [], [], False

    # Divide por ';', ',', quebras de linha ou espaços em branco
    raw_chunks = [c.strip() for c in re.split(r"[;,\r\n\s]+", cleaned) if c.strip()]
    valid_addrs: List[str] = []
    invalid_chunks: List[str] = []

    for chunk in raw_chunks:
        # Se o usuário colou uma URL inteira (ex: https://app.uniswap.org/explore/pools/bnb/0x...), extrai o 0x...
        embedded_matches = HEX_EMBEDDED_REGEX.findall(chunk)
        if embedded_matches:
            # Pega o maior match hexadecimal (ex: endereço da pool de 42 ou 66 chars)
            candidate = max(embedded_matches, key=len)
            if is_valid_hex_pool_address(candidate):
                norm_a = normalize_hex_address(candidate)
                if norm_a not in valid_addrs:
                    valid_addrs.append(norm_a)
            else:
                invalid_chunks.append(chunk)
        else:
            invalid_chunks.append(chunk)

    exceeded = len(valid_addrs) > max_items
    return valid_addrs[:max_items], invalid_chunks, exceeded


def is_valid_hex_pool_address(addr: str) -> bool:
    cleaned = sanitize_user_input_text(addr)
    return 3 <= len(cleaned) <= 66 and bool(HEX_POOL_ADDRESS_REGEX.match(cleaned))


def normalize_hex_address(addr: str) -> str:
    cleaned = sanitize_user_input_text(addr)
    if cleaned.lower().startswith("0x"):
        return "0x" + cleaned[2:].lower()
    return cleaned.lower()


def normalize_chain_name(raw_chain: str) -> str:
    c = raw_chain.strip().lower()
    aliases = {
        "optimism": "op",
        "op mainnet": "op",
        "op mainnet (optimism)": "op",
        "bsc": "bnb",
        "bnb chain": "bnb",
        "robinhood chain": "robinhood",
    }
    return aliases.get(c, c)


def normalize_pair_name(raw_pair: str) -> str:
    for sep in ["/", "-", "_"]:
        if sep in raw_pair:
            parts = [p.strip().upper() for p in raw_pair.split(sep) if p.strip()]
            if len(parts) == 2:
                return f"{parts[0]}/{parts[1]}"
    return raw_pair.strip().upper()


def extract_pair_tokens(pair: str) -> List[str]:
    for sep in ["/", "-", "_"]:
        if sep in pair:
            return [t.strip().upper() for t in pair.split(sep) if t.strip()]
    return [pair.strip().upper()]


def is_rwa_token(symbol: str) -> bool:
    tok = symbol.strip().upper()
    if not tok:
        return False
    if tok in RWA_TOKENS:
        return True

    clean_dot = re.sub(r"(\.D|\.X|\.O|-RWA|_RWA)$", "", tok)
    if clean_dot in RWA_TOKENS:
        return True

    if len(clean_dot) >= 4:
        if clean_dot[0] in {"X", "W", "B", "D", "O"} and clean_dot[1:] in RWA_BASE_TICKERS_FOR_PREFIXES:
            return True
        if clean_dot[-1] in {"X", "D"} and clean_dot[:-1] in RWA_BASE_TICKERS_FOR_PREFIXES:
            return True

    return False


def pair_contains_rwa(pair: str) -> bool:
    return any(is_rwa_token(tok) for tok in extract_pair_tokens(pair))


def pair_contains_tokens(pair: str, blocklist: Set[str]) -> bool:
    return any(tok in blocklist for tok in extract_pair_tokens(pair))


def compute_daily_fee_metrics(
    snap: DailyPoolSnapshot,
    range_width_pct: float = 0.15,
) -> Dict[str, float]:
    tvl = max(snap.tvl_usd, 1.0)
    vol = max(snap.volume_24h_usd, 0.0)
    share = max(0.02, min(snap.active_liq_share, 1.0))

    width_factor = max(0.35, min(2.5, 0.15 / max(range_width_pct, 0.01)))
    concentration_boost = min(10.0, (1.0 / share) * width_factor)

    est_daily_fee_rate = ((vol * snap.fee_tier) / tvl) * concentration_boost
    est_apr = est_daily_fee_rate * 365.0

    return {
        "est_daily_fee_pct": est_daily_fee_rate * 100.0,
        "est_apr_pct": est_apr * 100.0,
    }


def evaluate_pool_on_date(
    pool_snaps: List[DailyPoolSnapshot],
    as_of_date: str,
    min_tvl_usd: float = 5_000.0,
    range_width_pct: float = 0.15,
    is_user_added: bool = False,
) -> Optional[Dict]:
    relevant = sorted([s for s in pool_snaps if s.date <= as_of_date], key=lambda x: x.date)
    if not relevant:
        # Se a pool só possui snapshot em data posterior (ex: pool recém-criada), usa o mais próximo disponível
        all_sorted = sorted(pool_snaps, key=lambda x: x.date)
        if not all_sorted:
            return None
        target_snap = all_sorted[0]
    else:
        target_snap = next((s for s in reversed(relevant) if s.date == as_of_date), relevant[-1])

    if target_snap is None or target_snap.tvl_usd < min_tvl_usd:
        return None

    fee_metrics = compute_daily_fee_metrics(target_snap, range_width_pct=range_width_pct)

    return {
        "date": target_snap.date,
        "chain": target_snap.chain,
        "version": target_snap.version,
        "pool_id": target_snap.pool_id,
        "pair": target_snap.pair,
        "fee_pct": target_snap.fee_tier * 100.0,
        "tvl_usd": target_snap.tvl_usd,
        "vol_24h_usd": target_snap.volume_24h_usd,
        "est_daily_fee_pct": fee_metrics["est_daily_fee_pct"],
        "est_apr_pct": fee_metrics["est_apr_pct"],
        "is_user_added": is_user_added,
    }


# ==============================================================================
# 2. BUSCA REAL NAS BASES ON-CHAIN DA UNISWAP (SUBGRAPH + GECKOTERMINAL + DEXSCREENER)
# ==============================================================================

def _build_candidate_subgraph_urls(
    target_chain: str,
    target_version: str,
    thegraph_api_key: str = "",
    custom_subgraph_url: str = "",
) -> List[Tuple[str, str]]:
    candidates: List[Tuple[str, str]] = []
    if custom_subgraph_url.strip():
        candidates.append(("Subgraph Customizado", custom_subgraph_url.strip()))

    clean_key = thegraph_api_key.strip() or os.getenv("THEGRAPH_API_KEY", "").strip()
    sg_id = (THEGRAPH_SUBGRAPH_IDS.get(target_chain) or {}).get(target_version, "")
    if clean_key and sg_id:
        gateway_auth_url = f"https://gateway.thegraph.com/api/{clean_key}/subgraphs/id/{sg_id}"
        candidates.append((f"The Graph Gateway ({target_version.upper()})", gateway_auth_url))

    for idx, pub_url in enumerate(PUBLIC_UNISWAP_SUBGRAPHS.get(target_chain, {}).get(target_version, []), start=1):
        candidates.append((f"Subgraph Público #{idx} ({target_version.upper()})", pub_url))

    return candidates


def _parse_subgraph_pool_object(
    pool_data: Dict,
    target_chain: str,
    target_version: str,
) -> List[DailyPoolSnapshot]:
    raw_id = str(pool_data.get("id") or "").strip()
    if not is_valid_hex_pool_address(raw_id):
        return []
    norm_addr = normalize_hex_address(raw_id)

    t0_obj = pool_data.get("token0") or pool_data.get("currency0") or {}
    t1_obj = pool_data.get("token1") or pool_data.get("currency1") or {}
    sym0 = str(t0_obj.get("symbol", "TOK0")).strip().upper()
    sym1 = str(t1_obj.get("symbol", "TOK1")).strip().upper()
    pair_name = f"{sym0}/{sym1}"

    raw_fee = pool_data.get("feeTier") if pool_data.get("feeTier") is not None else pool_data.get("fee", 3000)
    fee_tier = float(raw_fee) / 1_000_000.0

    current_tvl = max(float(pool_data.get("totalValueLockedUSD") or 0.0), 1.0)
    current_vol = max(float(pool_data.get("volumeUSD") or 0.0), 0.0)
    current_price = max(float(pool_data.get("token0Price") or 1.0), 1e-12)

    day_items = pool_data.get("poolDayData") or []
    snaps: List[DailyPoolSnapshot] = []

    if day_items:
        for item in reversed(day_items):
            dt_str = datetime.fromtimestamp(int(item["date"]), tz=timezone.utc).strftime("%Y-%m-%d")
            snaps.append(
                DailyPoolSnapshot(
                    date=dt_str,
                    chain=target_chain,
                    version=target_version,
                    pool_id=norm_addr,
                    pair=pair_name,
                    fee_tier=fee_tier,
                    tvl_usd=max(float(item.get("tvlUSD") or current_tvl), 1.0),
                    volume_24h_usd=max(float(item.get("volumeUSD") or 0.0), 0.0),
                    rel_price=max(float(item.get("token0Price") or current_price), 1e-12),
                    active_liq_share=0.22,
                )
            )
    else:
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        snaps.append(
            DailyPoolSnapshot(
                date=today_str,
                chain=target_chain,
                version=target_version,
                pool_id=norm_addr,
                pair=pair_name,
                fee_tier=fee_tier,
                tvl_usd=current_tvl,
                volume_24h_usd=current_vol,
                rel_price=current_price,
                active_liq_share=0.22,
            )
        )

    return snaps


def _query_subgraph_top_pools(
    endpoint: str,
    target_chain: str,
    target_version: str,
    limit: int = 80,
) -> List[DailyPoolSnapshot]:
    queries_to_try = [
        f"""
        query TopPoolsV3 {{
          pools(
            first: {limit},
            orderBy: volumeUSD,
            orderDirection: desc,
            where: {{ totalValueLockedUSD_gt: "5000" }}
          ) {{
            id
            feeTier
            totalValueLockedUSD
            volumeUSD
            token0Price
            token0 {{ symbol }}
            token1 {{ symbol }}
            poolDayData(first: 75, orderBy: date, orderDirection: desc) {{
              date
              tvlUSD
              volumeUSD
              token0Price
            }}
          }}
        }}
        """,
        f"""
        query TopPoolsV4 {{
          pools(
            first: {limit},
            orderBy: volumeUSD,
            orderDirection: desc,
            where: {{ totalValueLockedUSD_gt: "5000" }}
          ) {{
            id
            fee
            totalValueLockedUSD
            volumeUSD
            token0Price
            currency0 {{ symbol }}
            currency1 {{ symbol }}
            poolDayData(first: 75, orderBy: date, orderDirection: desc) {{
              date
              tvlUSD
              volumeUSD
              token0Price
            }}
          }}
        }}
        """,
    ]

    for gql in queries_to_try:
        try:
            resp = requests.post(endpoint, json={"query": gql}, timeout=10)
            if resp.status_code != 200:
                continue
            payload = resp.json()
            pools_list = (payload.get("data") or {}).get("pools") or []
            if not pools_list:
                continue

            all_snaps: List[DailyPoolSnapshot] = []
            for p_obj in pools_list:
                all_snaps.extend(_parse_subgraph_pool_object(p_obj, target_chain, target_version))
            if all_snaps:
                return all_snaps
        except Exception:
            continue

    return []


def _fetch_geckoterminal_ohlcv_series(
    net_slug: str,
    norm_addr: str,
    target_chain: str,
    detected_ver: str,
    pair_name: str,
    fee_tier: float,
    tvl_usd: float,
    vol_24h: float,
    base_price_quote: float,
    before_timestamp: Optional[int] = None,
    limit: int = 100,
) -> List[DailyPoolSnapshot]:
    headers = {"Accept": "application/json"}
    ohlcv_url = f"https://api.geckoterminal.com/api/v2/networks/{net_slug}/pools/{norm_addr}/ohlcv/day?limit={limit}"
    if before_timestamp is not None:
        ohlcv_url += f"&before_timestamp={int(before_timestamp)}"

    snaps: List[DailyPoolSnapshot] = []

    try:
        ohlcv_resp = requests.get(ohlcv_url, headers=headers, timeout=10)
        if ohlcv_resp.status_code == 200:
            ohlcv_list = (((ohlcv_resp.json() or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
            for candle in sorted(ohlcv_list, key=lambda x: x[0]):
                dt_str = datetime.fromtimestamp(int(candle[0]), tz=timezone.utc).strftime("%Y-%m-%d")
                close_p = max(float(candle[4] or base_price_quote), 1e-12)
                c_vol = max(float(candle[5] or 0.0), 0.0)
                snaps.append(
                    DailyPoolSnapshot(
                        date=dt_str,
                        chain=target_chain,
                        version=detected_ver,
                        pool_id=norm_addr,
                        pair=pair_name,
                        fee_tier=fee_tier,
                        tvl_usd=tvl_usd,
                        volume_24h_usd=c_vol,
                        rel_price=close_p,
                        active_liq_share=0.22,
                    )
                )
    except Exception:
        pass

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if not snaps:
        snaps.append(
            DailyPoolSnapshot(
                date=today_str,
                chain=target_chain,
                version=detected_ver,
                pool_id=norm_addr,
                pair=pair_name,
                fee_tier=fee_tier,
                tvl_usd=tvl_usd,
                volume_24h_usd=vol_24h,
                rel_price=base_price_quote,
                active_liq_share=0.22,
            )
        )
    else:
        if snaps[-1].date == today_str:
            snaps[-1].tvl_usd = tvl_usd
            if vol_24h > 0:
                snaps[-1].volume_24h_usd = vol_24h
            snaps[-1].rel_price = base_price_quote
        elif before_timestamp is None:
            snaps.append(
                DailyPoolSnapshot(
                    date=today_str,
                    chain=target_chain,
                    version=detected_ver,
                    pool_id=norm_addr,
                    pair=pair_name,
                    fee_tier=fee_tier,
                    tvl_usd=tvl_usd,
                    volume_24h_usd=vol_24h,
                    rel_price=base_price_quote,
                    active_liq_share=0.22,
                )
            )

    return snaps


def _parse_geckoterminal_pool_item(
    data_obj: Dict,
    target_chain: str,
    default_version: str = "v3",
) -> Optional[Tuple[str, str, str, float, float, float, float]]:
    attrs = data_obj.get("attributes") or {}
    raw_addr = str(attrs.get("address") or "").strip()
    if not raw_addr:
        raw_id = str(data_obj.get("id") or "")
        if "_" in raw_id:
            raw_addr = raw_id.split("_", 1)[1].strip()
    if not is_valid_hex_pool_address(raw_addr):
        return None

    norm_addr = normalize_hex_address(raw_addr)
    raw_name = str(attrs.get("name") or "").strip()
    clean_name = re.sub(r"\s+\d+(\.\d+)?%\s*$", "", raw_name).strip()
    pair_name = normalize_pair_name(clean_name) if clean_name else "TOK0/TOK1"

    fee_match = re.search(r"(\d+(?:\.\d+)?)%", raw_name)
    fee_tier = (float(fee_match.group(1)) / 100.0) if fee_match else 0.0030

    tvl_usd = max(float(attrs.get("reserve_in_usd") or 0.0), 1.0)
    vol_obj = attrs.get("volume_usd") or {}
    vol_24h = max(float(vol_obj.get("h24") or 0.0), 0.0)
    base_price_quote = max(float(attrs.get("base_token_price_quote_token") or 1.0), 1e-12)

    dex_id = str(((data_obj.get("relationships") or {}).get("dex") or {}).get("data", {}).get("id", "")).lower()
    detected_ver = "v4" if ("v4" in dex_id or len(norm_addr) > 42) else default_version

    return norm_addr, detected_ver, pair_name, fee_tier, tvl_usd, vol_24h, base_price_quote


def _fetch_geckoterminal_discovery_pools(target_chain: str) -> List[DailyPoolSnapshot]:
    net_slug = GECKOTERMINAL_CHAIN_SLUGS.get(target_chain)
    if not net_slug:
        return []

    headers = {"Accept": "application/json"}
    candidate_urls: List[str] = [
        f"https://api.geckoterminal.com/api/v2/networks/{net_slug}/trending_pools?page=1",
        f"https://api.geckoterminal.com/api/v2/networks/{net_slug}/pools?page=1",
        f"https://api.geckoterminal.com/api/v2/networks/{net_slug}/pools?page=2",
    ]
    for dex_slug in GECKOTERMINAL_UNISWAP_DEX_IDS.get(target_chain, []):
        candidate_urls.append(f"https://api.geckoterminal.com/api/v2/networks/{net_slug}/dexes/{dex_slug}/pools?page=1")

    discovered_meta: Dict[str, Tuple[str, str, float, float, float, float]] = {}

    for url in candidate_urls:
        try:
            resp = requests.get(url, headers=headers, timeout=8)
            if resp.status_code != 200:
                continue
            items = (resp.json() or {}).get("data") or []
            for item in items:
                dex_id = str(((item.get("relationships") or {}).get("dex") or {}).get("data", {}).get("id", "")).lower()
                if target_chain != "robinhood" and dex_id and "uniswap" not in dex_id:
                    continue
                parsed = _parse_geckoterminal_pool_item(item, target_chain)
                if not parsed:
                    continue
                norm_addr, det_ver, pair_name, fee_tier, tvl_usd, vol_24h, base_p = parsed
                if tvl_usd < 1_000.0:
                    continue
                if norm_addr not in discovered_meta or vol_24h > discovered_meta[norm_addr][4]:
                    discovered_meta[norm_addr] = (det_ver, pair_name, fee_tier, tvl_usd, vol_24h, base_p)
        except Exception:
            continue

    ranked_addrs = sorted(
        discovered_meta.keys(),
        key=lambda a: (discovered_meta[a][4] * discovered_meta[a][2]) / max(discovered_meta[a][3], 1.0),
        reverse=True,
    )[:30]

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    all_snaps: List[DailyPoolSnapshot] = []

    for idx_a, norm_addr in enumerate(ranked_addrs):
        det_ver, pair_name, fee_tier, tvl_usd, vol_24h, base_p = discovered_meta[norm_addr]
        if idx_a < 18:
            snaps = _fetch_geckoterminal_ohlcv_series(
                net_slug=net_slug,
                norm_addr=norm_addr,
                target_chain=target_chain,
                detected_ver=det_ver,
                pair_name=pair_name,
                fee_tier=fee_tier,
                tvl_usd=tvl_usd,
                vol_24h=vol_24h,
                base_price_quote=base_p,
                limit=80,
            )
            all_snaps.extend(snaps)
        else:
            all_snaps.append(
                DailyPoolSnapshot(
                    date=today_str,
                    chain=target_chain,
                    version=det_ver,
                    pool_id=norm_addr,
                    pair=pair_name,
                    fee_tier=fee_tier,
                    tvl_usd=tvl_usd,
                    volume_24h_usd=vol_24h,
                    rel_price=base_p,
                    active_liq_share=0.22,
                )
            )

    return all_snaps


def _fetch_dexscreener_uniswap_search(target_chain: str) -> List[DailyPoolSnapshot]:
    ds_chain = DEXSCREENER_CHAIN_SLUGS.get(target_chain)
    if not ds_chain:
        return []

    queries = [f"uniswap {ds_chain}", f"{ds_chain} WBNB", f"{ds_chain} ETH", f"{ds_chain} USDC"]
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    seen_addrs: Set[str] = set()
    snaps: List[DailyPoolSnapshot] = []

    for q in queries:
        try:
            resp = requests.get(
                f"https://api.dexscreener.com/latest/dex/search?q={urllib.parse.quote(q)}",
                timeout=8,
            )
            if resp.status_code != 200:
                continue
            pairs = (resp.json() or {}).get("pairs") or []
            for p0 in pairs:
                if str(p0.get("chainId") or "").lower() != ds_chain:
                    continue
                dex_id = str(p0.get("dexId") or "").lower()
                if "uniswap" not in dex_id:
                    continue
                raw_addr = str(p0.get("pairAddress") or "").strip()
                if not is_valid_hex_pool_address(raw_addr):
                    continue
                norm_addr = normalize_hex_address(raw_addr)
                if norm_addr in seen_addrs:
                    continue
                seen_addrs.add(norm_addr)

                base_sym = str((p0.get("baseToken") or {}).get("symbol", "TOK0")).strip().upper()
                quote_sym = str((p0.get("quoteToken") or {}).get("symbol", "TOK1")).strip().upper()
                pair_name = f"{base_sym}/{quote_sym}"

                tvl_usd = max(float((p0.get("liquidity") or {}).get("usd") or 0.0), 1.0)
                vol_24h = max(float((p0.get("volume") or {}).get("h24") or 0.0), 0.0)
                price_native = max(float(p0.get("priceNative") or 1.0), 1e-12)

                labels = [str(x).lower() for x in (p0.get("labels") or [])]
                detected_ver = "v4" if ("v4" in labels or len(norm_addr) > 42) else "v3"
                fee_tier = 0.0030
                for lbl in labels:
                    m_fee = re.search(r"(\d+(?:\.\d+)?)%", lbl)
                    if m_fee:
                        fee_tier = float(m_fee.group(1)) / 100.0
                        break

                snaps.append(
                    DailyPoolSnapshot(
                        date=today_str,
                        chain=target_chain,
                        version=detected_ver,
                        pool_id=norm_addr,
                        pair=pair_name,
                        fee_tier=fee_tier,
                        tvl_usd=tvl_usd,
                        volume_24h_usd=vol_24h,
                        rel_price=price_native,
                        active_liq_share=0.22,
                    )
                )
        except Exception:
            continue

    return snaps


@st.cache_data(ttl=300, show_spinner=False)
def load_real_uniswap_universe(
    chains_tuple: Tuple[str, ...],
    thegraph_api_key: str = "",
    custom_subgraph_url: str = "",
) -> Tuple[List[DailyPoolSnapshot], List[str]]:
    all_snaps: List[DailyPoolSnapshot] = []
    sources_used: List[str] = []

    for ch in chains_tuple:
        if ch not in SUPPORTED_CHAINS:
            continue

        for ver in SUPPORTED_VERSIONS:
            candidates = _build_candidate_subgraph_urls(
                target_chain=ch,
                target_version=ver,
                thegraph_api_key=thegraph_api_key,
                custom_subgraph_url=custom_subgraph_url,
            )
            for label, endpoint in candidates:
                sg_snaps = _query_subgraph_top_pools(endpoint, ch, ver, limit=80)
                if sg_snaps:
                    all_snaps.extend(sg_snaps)
                    sources_used.append(f"{CHAIN_LABELS[ch]} ({label})")
                    break

        gt_snaps = _fetch_geckoterminal_discovery_pools(ch)
        if gt_snaps:
            all_snaps.extend(gt_snaps)
            sources_used.append(f"{CHAIN_LABELS[ch]} (GeckoTerminal Uniswap)")

        ds_snaps = _fetch_dexscreener_uniswap_search(ch)
        if ds_snaps:
            all_snaps.extend(ds_snaps)
            sources_used.append(f"{CHAIN_LABELS[ch]} (DexScreener Uniswap)")

    dedup: Dict[Tuple[str, str, str], DailyPoolSnapshot] = {}
    for s in all_snaps:
        k = (s.chain, normalize_hex_address(s.pool_id), s.date)
        if k not in dedup or s.volume_24h_usd > dedup[k].volume_24h_usd:
            dedup[k] = s

    return list(dedup.values()), list(dict.fromkeys(sources_used))


def _query_uniswap_subgraph_single_pool(
    endpoint: str,
    norm_addr: str,
    target_chain: str,
    target_version: str,
) -> Optional[List[DailyPoolSnapshot]]:
    queries_to_try = [
        """
        query GetPoolStandard($poolId: ID!) {
          pool(id: $poolId) {
            id
            feeTier
            totalValueLockedUSD
            volumeUSD
            token0Price
            token0 { symbol }
            token1 { symbol }
            poolDayData(first: 75, orderBy: date, orderDirection: desc) {
              date
              tvlUSD
              volumeUSD
              token0Price
            }
          }
        }
        """,
        """
        query GetPoolV4Alt($poolId: ID!) {
          pool(id: $poolId) {
            id
            fee
            totalValueLockedUSD
            volumeUSD
            token0Price
            currency0 { symbol }
            currency1 { symbol }
            poolDayData(first: 75, orderBy: date, orderDirection: desc) {
              date
              tvlUSD
              volumeUSD
              token0Price
            }
          }
        }
        """,
    ]

    for gql in queries_to_try:
        try:
            resp = requests.post(
                endpoint,
                json={"query": gql, "variables": {"poolId": norm_addr}},
                timeout=8,
            )
            if resp.status_code != 200:
                continue
            payload = resp.json()
            pool_data = (payload.get("data") or {}).get("pool")
            if not pool_data:
                continue
            snaps = _parse_subgraph_pool_object(pool_data, target_chain, target_version)
            if snaps:
                return snaps
        except Exception:
            continue

    return None


def _query_geckoterminal_single_pool(
    norm_addr: str,
    target_chain: str,
    target_version: str,
) -> Optional[Tuple[List[DailyPoolSnapshot], str]]:
    net_slug = GECKOTERMINAL_CHAIN_SLUGS.get(target_chain)
    if not net_slug:
        return None

    headers = {"Accept": "application/json"}
    pool_url = f"https://api.geckoterminal.com/api/v2/networks/{net_slug}/pools/{norm_addr}"

    try:
        resp = requests.get(pool_url, headers=headers, timeout=8)
        if resp.status_code != 200:
            return None

        data_obj = (resp.json() or {}).get("data") or {}
        parsed = _parse_geckoterminal_pool_item(data_obj, target_chain, default_version=target_version)
        if not parsed:
            return None

        _, detected_ver, pair_name, fee_tier, tvl_usd, vol_24h, base_price_quote = parsed
        snaps = _fetch_geckoterminal_ohlcv_series(
            net_slug=net_slug,
            norm_addr=norm_addr,
            target_chain=target_chain,
            detected_ver=detected_ver,
            pair_name=pair_name,
            fee_tier=fee_tier,
            tvl_usd=tvl_usd,
            vol_24h=vol_24h,
            base_price_quote=base_price_quote,
            limit=80,
        )
        origin_desc = f"GeckoTerminal ({CHAIN_LABELS.get(target_chain, target_chain.upper())} • {detected_ver.upper()})"
        return snaps, origin_desc
    except Exception:
        return None


def _query_dexscreener_single_pool(
    norm_addr: str,
    target_chain: str,
    target_version: str,
) -> Optional[Tuple[List[DailyPoolSnapshot], str]]:
    ds_chain = DEXSCREENER_CHAIN_SLUGS.get(target_chain)
    if not ds_chain:
        return None

    urls_to_try = [
        f"https://api.dexscreener.com/latest/dex/pairs/{ds_chain}/{norm_addr}",
        f"https://api.dexscreener.com/latest/dex/search?q={norm_addr}",
    ]
    for url in urls_to_try:
        try:
            resp = requests.get(url, timeout=8)
            if resp.status_code != 200:
                continue
            payload = resp.json() or {}
            pairs = payload.get("pairs") or ([] if not payload.get("pair") else [payload["pair"]])
            if not pairs:
                continue

            matched_pair = None
            for p_cand in pairs:
                c_id = str(p_cand.get("chainId") or "").lower()
                p_addr = normalize_hex_address(str(p_cand.get("pairAddress") or ""))
                if c_id == ds_chain and (p_addr == norm_addr or len(pairs) == 1):
                    matched_pair = p_cand
                    break
            if not matched_pair:
                continue

            p0 = matched_pair
            base_sym = str((p0.get("baseToken") or {}).get("symbol", "TOK0")).strip().upper()
            quote_sym = str((p0.get("quoteToken") or {}).get("symbol", "TOK1")).strip().upper()
            pair_name = f"{base_sym}/{quote_sym}"

            tvl_usd = max(float((p0.get("liquidity") or {}).get("usd") or 0.0), 1.0)
            vol_24h = max(float((p0.get("volume") or {}).get("h24") or 0.0), 0.0)
            price_native = max(float(p0.get("priceNative") or 1.0), 1e-12)

            labels = [str(x).lower() for x in (p0.get("labels") or [])]
            detected_ver = "v4" if ("v4" in labels or len(norm_addr) > 42) else target_version
            fee_tier = 0.0030
            for lbl in labels:
                m_fee = re.search(r"(\d+(?:\.\d+)?)%", lbl)
                if m_fee:
                    fee_tier = float(m_fee.group(1)) / 100.0
                    break

            net_slug = GECKOTERMINAL_CHAIN_SLUGS.get(target_chain)
            if net_slug:
                snaps = _fetch_geckoterminal_ohlcv_series(
                    net_slug=net_slug,
                    norm_addr=norm_addr,
                    target_chain=target_chain,
                    detected_ver=detected_ver,
                    pair_name=pair_name,
                    fee_tier=fee_tier,
                    tvl_usd=tvl_usd,
                    vol_24h=vol_24h,
                    base_price_quote=price_native,
                    limit=80,
                )
                return snaps, f"DexScreener + GeckoTerminal ({CHAIN_LABELS.get(target_chain, target_chain.upper())} • {detected_ver.upper()})"

            today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            snap = DailyPoolSnapshot(
                date=today_str,
                chain=target_chain,
                version=detected_ver,
                pool_id=norm_addr,
                pair=pair_name,
                fee_tier=fee_tier,
                tvl_usd=tvl_usd,
                volume_24h_usd=vol_24h,
                rel_price=price_native,
                active_liq_share=0.22,
            )
            return [snap], f"DexScreener ({CHAIN_LABELS.get(target_chain, target_chain.upper())} • {detected_ver.upper()})"
        except Exception:
            continue
    return None


@st.cache_data(ttl=300, show_spinner=False)
def fetch_real_uniswap_pool_history(
    pool_address: str,
    selected_chain: str,
    thegraph_api_key: str = "",
    custom_subgraph_url: str = "",
) -> Tuple[List[DailyPoolSnapshot], str, List[str]]:
    norm_addr = normalize_hex_address(pool_address)
    target_chain = normalize_chain_name(selected_chain)
    inferred_version = "v4" if len(norm_addr) > 42 else "v3"
    tried_sources: List[str] = []

    versions_order = [inferred_version, "v4" if inferred_version == "v3" else "v3"]
    for ver in versions_order:
        candidates = _build_candidate_subgraph_urls(
            target_chain=target_chain,
            target_version=ver,
            thegraph_api_key=thegraph_api_key,
            custom_subgraph_url=custom_subgraph_url,
        )
        for label, endpoint in candidates:
            tried_sources.append(f"{label}: `{endpoint}`")
            snaps = _query_uniswap_subgraph_single_pool(
                endpoint=endpoint,
                norm_addr=norm_addr,
                target_chain=target_chain,
                target_version=ver,
            )
            if snaps:
                return snaps, f"{label} ({CHAIN_LABELS.get(target_chain, target_chain.upper())})", tried_sources

    tried_sources.append(f"GeckoTerminal On-Chain API (`{GECKOTERMINAL_CHAIN_SLUGS.get(target_chain, target_chain)}`)")
    gt_res = _query_geckoterminal_single_pool(
        norm_addr=norm_addr,
        target_chain=target_chain,
        target_version=inferred_version,
    )
    if gt_res:
        return gt_res[0], gt_res[1], tried_sources

    tried_sources.append(f"DexScreener API (`{DEXSCREENER_CHAIN_SLUGS.get(target_chain, target_chain)}`)")
    ds_res = _query_dexscreener_single_pool(
        norm_addr=norm_addr,
        target_chain=target_chain,
        target_version=inferred_version,
    )
    if ds_res:
        return ds_res[0], ds_res[1], tried_sources

    return [], "", tried_sources


def find_pool_across_supported_chains(
    pool_address: str,
    preferred_chains: List[str],
    base_pools_by_chain_addr: Dict[Tuple[str, str], List[DailyPoolSnapshot]],
    base_pools_by_addr_only: Dict[str, List[DailyPoolSnapshot]],
    thegraph_api_key: str = "",
    custom_subgraph_url: str = "",
) -> Tuple[Optional[str], List[DailyPoolSnapshot], str, List[str]]:
    norm_addr = normalize_hex_address(pool_address)
    search_order = list(dict.fromkeys([c for c in preferred_chains if c in SUPPORTED_CHAINS] + SUPPORTED_CHAINS))

    for ch in search_order:
        if (ch, norm_addr) in base_pools_by_chain_addr and len(base_pools_by_chain_addr[(ch, norm_addr)]) > 1:
            snaps = base_pools_by_chain_addr[(ch, norm_addr)]
            return ch, snaps, f"Base On-Chain Carregada ({CHAIN_LABELS.get(ch, ch.upper())})", []

    all_tried: List[str] = []
    for ch in search_order:
        snaps, origin_label, tried = fetch_real_uniswap_pool_history(
            pool_address=norm_addr,
            selected_chain=ch,
            thegraph_api_key=thegraph_api_key,
            custom_subgraph_url=custom_subgraph_url,
        )
        all_tried.extend([f"[{CHAIN_LABELS.get(ch, ch.upper())}] {t}" for t in tried])
        if snaps:
            return ch, snaps, origin_label, all_tried

    if norm_addr in base_pools_by_addr_only:
        snaps = base_pools_by_addr_only[norm_addr]
        ch = snaps[-1].chain
        return ch, snaps, f"Base On-Chain ({CHAIN_LABELS.get(ch, ch.upper())})", all_tried

    return None, [], "", all_tried


@st.cache_data(ttl=300, show_spinner=False)
def fetch_exact_60d_volume_series_cached(
    chain: str,
    pool_id: str,
    as_of_date: str,
    pair_name: str,
    version: str,
    fee_tier: float,
    tvl_usd: float,
    vol_on_date: float,
    rel_price: float,
    thegraph_api_key: str = "",
    custom_subgraph_url: str = "",
) -> List[Tuple[str, float]]:
    norm_addr = normalize_hex_address(pool_id)
    ref_dt = datetime.strptime(as_of_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    start_dt = ref_dt - timedelta(days=59)
    start_str = start_dt.strftime("%Y-%m-%d")

    vol_by_day: Dict[str, float] = {}

    net_slug = GECKOTERMINAL_CHAIN_SLUGS.get(chain)
    if net_slug:
        before_ts = int((ref_dt + timedelta(days=1)).timestamp())
        gt_snaps = _fetch_geckoterminal_ohlcv_series(
            net_slug=net_slug,
            norm_addr=norm_addr,
            target_chain=chain,
            detected_ver=version,
            pair_name=pair_name,
            fee_tier=fee_tier,
            tvl_usd=tvl_usd,
            vol_24h=vol_on_date,
            base_price_quote=rel_price,
            before_timestamp=before_ts,
            limit=90,
        )
        for s in gt_snaps:
            if start_str <= s.date <= as_of_date:
                vol_by_day[s.date] = max(vol_by_day.get(s.date, 0.0), float(s.volume_24h_usd))

    if len(vol_by_day) <= 1:
        for ver_try in [version, "v4" if version == "v3" else "v3"]:
            candidates = _build_candidate_subgraph_urls(
                target_chain=chain,
                target_version=ver_try,
                thegraph_api_key=thegraph_api_key,
                custom_subgraph_url=custom_subgraph_url,
            )
            for _, endpoint in candidates:
                sg_snaps = _query_uniswap_subgraph_single_pool(
                    endpoint=endpoint,
                    norm_addr=norm_addr,
                    target_chain=chain,
                    target_version=ver_try,
                )
                if sg_snaps:
                    for s in sg_snaps:
                        if start_str <= s.date <= as_of_date:
                            vol_by_day[s.date] = max(vol_by_day.get(s.date, 0.0), float(s.volume_24h_usd))
                    break
            if len(vol_by_day) > 1:
                break

    if vol_on_date > 0:
        vol_by_day[as_of_date] = max(vol_by_day.get(as_of_date, 0.0), float(vol_on_date))
    elif as_of_date not in vol_by_day:
        vol_by_day[as_of_date] = 0.0

    full_60d_series: List[Tuple[str, float]] = []
    for offset in range(59, -1, -1):
        d_str = (ref_dt - timedelta(days=offset)).strftime("%Y-%m-%d")
        full_60d_series.append((d_str, float(vol_by_day.get(d_str, 0.0))))

    return full_60d_series


def build_complete_60d_series_for_pool(
    chain: str,
    pool_id: str,
    as_of_date: str,
    existing_snaps: List[DailyPoolSnapshot],
    vol_on_date: float,
    pair_name: str,
    version: str,
    fee_tier: float,
    tvl_usd: float,
    thegraph_api_key: str = "",
    custom_subgraph_url: str = "",
) -> List[Tuple[str, float]]:
    norm_addr = normalize_hex_address(pool_id)
    ref_dt = datetime.strptime(as_of_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    start_str = (ref_dt - timedelta(days=59)).strftime("%Y-%m-%d")

    local_by_day: Dict[str, float] = {
        s.date: float(s.volume_24h_usd)
        for s in existing_snaps
        if start_str <= s.date <= as_of_date
    }

    if len(local_by_day) >= 5:
        if vol_on_date > 0:
            local_by_day[as_of_date] = max(local_by_day.get(as_of_date, 0.0), float(vol_on_date))
        series: List[Tuple[str, float]] = []
        for offset in range(59, -1, -1):
            d_str = (ref_dt - timedelta(days=offset)).strftime("%Y-%m-%d")
            series.append((d_str, float(local_by_day.get(d_str, 0.0))))
        return series

    rel_p = existing_snaps[-1].rel_price if existing_snaps else 1.0
    fetched_series = fetch_exact_60d_volume_series_cached(
        chain=chain,
        pool_id=norm_addr,
        as_of_date=as_of_date,
        pair_name=pair_name,
        version=version,
        fee_tier=fee_tier,
        tvl_usd=tvl_usd,
        vol_on_date=vol_on_date,
        rel_price=rel_p,
        thegraph_api_key=thegraph_api_key,
        custom_subgraph_url=custom_subgraph_url,
    )

    merged = dict(fetched_series)
    for d_k, v_k in local_by_day.items():
        if v_k > merged.get(d_k, 0.0):
            merged[d_k] = v_k

    return [
        ((ref_dt - timedelta(days=offset)).strftime("%Y-%m-%d"), float(merged.get((ref_dt - timedelta(days=offset)).strftime("%Y-%m-%d"), 0.0)))
        for offset in range(59, -1, -1)
    ]


def load_snapshots_from_df(df: pd.DataFrame) -> List[DailyPoolSnapshot]:
    snaps: List[DailyPoolSnapshot] = []
    for _, row in df.iterrows():
        ver = str(row["version"]).strip().lower()
        ch = normalize_chain_name(str(row["chain"]))
        if ver not in SUPPORTED_VERSIONS or ch not in SUPPORTED_CHAINS:
            continue
        snaps.append(
            DailyPoolSnapshot(
                date=str(row["date"]).strip(),
                chain=ch,
                version=ver,
                pool_id=normalize_hex_address(str(row["pool_id"])),
                pair=normalize_pair_name(str(row["pair"])),
                fee_tier=float(row["fee_tier"]),
                tvl_usd=float(row["tvl_usd"]),
                volume_24h_usd=float(row["volume_24h_usd"]),
                rel_price=float(row["rel_price"]),
                active_liq_share=float(row.get("active_liq_share", 0.25)),
            )
        )
    return snaps


# ==============================================================================
# 3. GERAÇÃO DE LINKS EXTERNOS, GRÁFICO 60D & TABELA REORDENÁVEL (v15)
# ==============================================================================

def build_uniswap_pool_url(chain: str, pool_id: str) -> str:
    slug = UNISWAP_EXPLORE_CHAIN_SLUGS.get(chain, chain)
    return f"https://app.uniswap.org/explore/pools/{slug}/{pool_id}"


def build_dexscreener_pool_url(chain: str, pool_id: str) -> str:
    slug = DEXSCREENER_CHAIN_SLUGS.get(chain, chain)
    return f"https://dexscreener.com/{slug}/{pool_id}"


def build_volume_chart_html_b64(
    pair: str,
    chain_label: str,
    version: str,
    pool_id: str,
    as_of_date: str,
    vol_series: List[Tuple[str, float]],
) -> str:
    ref_dt = datetime.strptime(as_of_date, "%Y-%m-%d")
    vol_map = {d: float(v) for d, v in vol_series}

    window_points: List[Tuple[str, float]] = []
    for offset in range(59, -1, -1):
        d_str = (ref_dt - timedelta(days=offset)).strftime("%Y-%m-%d")
        window_points.append((d_str, float(vol_map.get(d_str, 0.0))))

    labels_js = json.dumps([p[0] for p in window_points])
    values_js = json.dumps([round(p[1], 2) for p in window_points])
    max_v = max((p[1] for p in window_points), default=0.0)
    non_zero_vals = [p[1] for p in window_points if p[1] > 0]
    min_v = min(non_zero_vals) if non_zero_vals else 0.0
    avg_v = sum(p[1] for p in window_points) / 60.0
    active_days_count = len(non_zero_vals)

    safe_title = html.escape(f"{pair} ({chain_label} • {version.upper()}) — Vol. 1D (60 dias)")
    safe_pool = html.escape(pool_id)
    safe_range = html.escape(
        f"{window_points[0][0]} até {window_points[-1][0]} (60 dias • {active_days_count} dias com volume negociado)"
    )

    daily_rows_html = "".join(
        f"<tr><td>{html.escape(d)}</td><td style='text-align:right'>${v:,.2f}</td></tr>"
        for d, v in reversed(window_points)
    )

    html_doc = f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8" />
<title>{safe_title}</title>
<style>
  body {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: #0e1117;
    color: #fafafa;
    margin: 0;
    padding: 24px 32px;
  }}
  .card {{
    background: #161b22;
    border: 1px solid #30363d;
    border-radius: 12px;
    padding: 20px 24px;
    max-width: 1180px;
    margin: 0 auto;
  }}
  h1 {{ margin: 0 0 6px 0; font-size: 22px; color: #00b4d8; }}
  .sub {{ color: #9ba1a6; font-size: 13px; margin-bottom: 18px; word-break: break-all; }}
  .kpis {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 12px;
    margin-bottom: 20px;
  }}
  .kpi {{
    background: #0e1117;
    border: 1px solid #262c36;
    border-radius: 8px;
    padding: 12px 14px;
  }}
  .kpi .lbl {{ font-size: 12px; color: #8b949e; }}
  .kpi .val {{ font-size: 18px; font-weight: 700; margin-top: 4px; color: #f0f6fc; }}
  canvas {{ width: 100%; height: 420px; display: block; background: #0e1117; border-radius: 8px; }}
  #tooltip {{
    position: fixed;
    pointer-events: none;
    background: rgba(22, 27, 34, 0.96);
    border: 1px solid #00b4d8;
    color: #fff;
    padding: 8px 10px;
    border-radius: 6px;
    font-size: 12px;
    display: none;
  }}
  .hist-table {{
    width: 100%;
    border-collapse: collapse;
    margin-top: 20px;
    font-size: 13px;
  }}
  .hist-table th, .hist-table td {{
    padding: 7px 12px;
    border-bottom: 1px solid #262c36;
    text-align: left;
  }}
  .hist-table th {{ background: #0e1117; color: #8b949e; }}
</style>
</head>
<body>
<div class="card">
  <h1>📊 {safe_title}</h1>
  <div class="sub">Pool: <code>{safe_pool}</code> &nbsp;|&nbsp; Período: <strong>{safe_range}</strong></div>
  <div class="kpis">
    <div class="kpi"><div class="lbl">Vol. 1D na Data ({html.escape(as_of_date)})</div><div class="val">${window_points[-1][1]:,.2f}</div></div>
    <div class="kpi"><div class="lbl">Média Diária (60 dias)</div><div class="val">${avg_v:,.2f}</div></div>
    <div class="kpi"><div class="lbl">Máximo no Período (60d)</div><div class="val">${max_v:,.2f}</div></div>
    <div class="kpi"><div class="lbl">Mínimo (dias ativos)</div><div class="val">${min_v:,.2f}</div></div>
  </div>
  <canvas id="volChart" width="1120" height="420"></canvas>
  <table class="hist-table">
    <thead>
      <tr><th>Data (60 dias: Data Pesquisada + 59 dias anteriores)</th><th style="text-align:right">Volume 1D (USD)</th></tr>
    </thead>
    <tbody>
      {daily_rows_html}
    </tbody>
  </table>
</div>
<div id="tooltip"></div>
<script>
  const labels = {labels_js};
  const values = {values_js};
  const canvas = document.getElementById('volChart');
  const ctx = canvas.getContext('2d');
  const tooltip = document.getElementById('tooltip');

  const padL = 88, padR = 26, padT = 26, padB = 64;
  const W = canvas.width, H = canvas.height;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;

  const maxVal = Math.max(...values, 1);
  const minVal = 0;

  function fmtUSD(v) {{
    if (v >= 1e6) return '$' + (v / 1e6).toFixed(2) + 'M';
    if (v >= 1e3) return '$' + (v / 1e3).toFixed(1) + 'K';
    return '$' + v.toFixed(2);
  }}

  ctx.clearRect(0, 0, W, H);
  ctx.strokeStyle = '#262c36';
  ctx.fillStyle = '#8b949e';
  ctx.font = '12px sans-serif';

  const steps = 5;
  for (let i = 0; i <= steps; i++) {{
    const y = padT + (plotH * i / steps);
    const val = maxVal * (1 - i / steps);
    ctx.beginPath();
    ctx.moveTo(padL, y);
    ctx.lineTo(W - padR, y);
    ctx.stroke();
    ctx.textAlign = 'right';
    ctx.fillText(fmtUSD(val), padL - 10, y + 4);
  }}

  const n = values.length;
  const coords = values.map((v, idx) => {{
    const x = padL + (n === 1 ? plotW / 2 : (idx / (n - 1)) * plotW);
    const y = padT + plotH - ((v - minVal) / (maxVal - minVal || 1)) * plotH;
    return {{ x, y, v, d: labels[idx] }};
  }});

  if (coords.length > 1) {{
    ctx.beginPath();
    ctx.moveTo(coords[0].x, padT + plotH);
    coords.forEach(c => ctx.lineTo(c.x, c.y));
    ctx.lineTo(coords[coords.length - 1].x, padT + plotH);
    ctx.closePath();
    ctx.fillStyle = 'rgba(0, 180, 216, 0.18)';
    ctx.fill();

    ctx.beginPath();
    coords.forEach((c, idx) => idx === 0 ? ctx.moveTo(c.x, c.y) : ctx.lineTo(c.x, c.y));
    ctx.strokeStyle = '#00b4d8';
    ctx.lineWidth = 2.4;
    ctx.stroke();
  }}

  const labelEvery = 5;
  coords.forEach((c, idx) => {{
    ctx.beginPath();
    ctx.arc(c.x, c.y, idx === n - 1 ? 5 : 3.2, 0, Math.PI * 2);
    ctx.fillStyle = idx === n - 1 ? '#10b981' : '#00b4d8';
    ctx.fill();

    if (idx % labelEvery === 0 || idx === n - 1) {{
      ctx.save();
      ctx.translate(c.x, padT + plotH + 14);
      ctx.rotate(-0.38);
      ctx.fillStyle = idx === n - 1 ? '#10b981' : '#8b949e';
      ctx.textAlign = 'right';
      ctx.fillText(c.d, 0, 0);
      ctx.restore();
    }}
  }});

  canvas.addEventListener('mousemove', (e) => {{
    const rect = canvas.getBoundingClientRect();
    const scaleX = W / rect.width;
    const mx = (e.clientX - rect.left) * scaleX;
    let nearest = coords[0];
    let bestDist = Infinity;
    coords.forEach(c => {{
      const dist = Math.abs(c.x - mx);
      if (dist < bestDist) {{ bestDist = dist; nearest = c; }}
    }});
    if (bestDist < 40) {{
      tooltip.style.display = 'block';
      tooltip.style.left = (e.clientX + 12) + 'px';
      tooltip.style.top = (e.clientY - 28) + 'px';
      tooltip.innerHTML = '<strong>' + nearest.d + '</strong><br/>Vol. 1D: $' + nearest.v.toLocaleString('en-US', {{minimumFractionDigits: 2, maximumFractionDigits: 2}});
    }} else {{
      tooltip.style.display = 'none';
    }}
  }});
  canvas.addEventListener('mouseleave', () => {{ tooltip.style.display = 'none'; }});
</script>
</body>
</html>"""

    return base64.b64encode(html_doc.encode("utf-8")).decode("ascii")


def render_results_table_with_actions(
    rows: List[Dict],
    as_of_date: str,
    vol_history_by_pool: Dict[Tuple[str, str], List[Tuple[str, float]]],
    initial_sort_col: str = "est_apr_pct",
    initial_sort_asc: bool = False,
) -> None:
    """
    Renderiza a tabela principal com ordenação interativa (crescente/decrescente)
    diretamente no cabeçalho das colunas APR, est. dia(%), TVL e vol. 1D,
    totalmente compatível com Brave Browser (Shields / bloqueio de clipboard).
    """
    table_rows_html: List[str] = []

    for rank_idx, r in enumerate(rows, start=1):
        norm_addr = normalize_hex_address(r["pool_id"])
        chain_code = r["chain"]
        chain_lbl = CHAIN_LABELS.get(chain_code, chain_code.upper())
        ver_lbl = r["version"].upper()
        pair_lbl = html.escape(r["pair"])
        is_user = bool(r.get("is_user_added", False))

        row_class = "user-row" if is_user else "auto-row"
        uniswap_url = html.escape(build_uniswap_pool_url(chain_code, norm_addr), quote=True)
        dexscreener_url = html.escape(build_dexscreener_pool_url(chain_code, norm_addr), quote=True)

        vol_series = vol_history_by_pool.get((chain_code, norm_addr), [(as_of_date, r["vol_24h_usd"])])
        chart_b64 = build_volume_chart_html_b64(
            pair=r["pair"],
            chain_label=chain_lbl,
            version=r["version"],
            pool_id=norm_addr,
            as_of_date=as_of_date,
            vol_series=vol_series,
        )

        copy_svg = """<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"></rect><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"></path></svg>"""
        uniswap_svg = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#FF007A" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"></circle><path d="M8 14s1.5 2 4 2 4-2 4-2"></path><line x1="9" y1="9" x2="9.01" y2="9"></line><line x1="15" y1="9" x2="15.01" y2="9"></line></svg>"""
        dexscreener_svg = """<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#38BDF8" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="6" y1="4" x2="6" y2="20"></line><rect x="4" y="7" width="4" height="8" fill="#38BDF8"></rect><line x1="12" y1="3" x2="12" y2="21"></line><rect x="10" y="9" width="4" height="7"></rect><line x1="18" y1="5" x2="18" y2="19"></line><rect x="16" y="6" width="4" height="9" fill="#38BDF8"></rect></svg>"""
        chart_svg = """<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#10B981" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="20" x2="18" y2="10"></line><line x1="12" y1="20" x2="12" y2="4"></line><line x1="6" y1="20" x2="6" y2="14"></line></svg>"""

        escaped_addr_attr = html.escape(norm_addr, quote=True)
        short_addr = f"{norm_addr[:6]}…{norm_addr[-4:]}"

        tr_html = f"""
        <tr class="{row_class}"
            data-est_apr_pct="{r['est_apr_pct']:.8f}"
            data-est_daily_fee_pct="{r['est_daily_fee_pct']:.8f}"
            data-tvl_usd="{r['tvl_usd']:.8f}"
            data-vol_24h_usd="{r['vol_24h_usd']:.8f}">
          <td class="num-col rank-cell">{rank_idx}</td>
          <td class="tools-col">
            <div class="action-group">
              <button type="button" class="copy-box" data-addr="{escaped_addr_attr}" title="Copiar endereço hexadecimal: {escaped_addr_attr}" onclick="copyPoolAddress(this)">
                {copy_svg}
                <span class="copy-label">{short_addr}</span>
              </button>
              <a class="icon-link" href="{uniswap_url}" target="_blank" rel="noopener noreferrer" title="Abrir pool na Uniswap (nova aba)">
                {uniswap_svg}
              </a>
              <a class="icon-link" href="{dexscreener_url}" target="_blank" rel="noopener noreferrer" title="Abrir gráfico com velas diárias no DexScreener (nova aba)">
                {dexscreener_svg}
              </a>
            </div>
          </td>
          <td class="pair-col">{pair_lbl}</td>
          <td>{html.escape(chain_lbl)}</td>
          <td>{html.escape(ver_lbl)}</td>
          <td class="num-col">{r['fee_pct']:.2f}%</td>
          <td class="num-col">{r['est_apr_pct']:,.2f}%</td>
          <td class="num-col">{r['est_daily_fee_pct']:.4f}%</td>
          <td class="num-col">${r['tvl_usd']:,.2f}</td>
          <td class="num-col">${r['vol_24h_usd']:,.2f}</td>
          <td class="last-col">
            <button type="button" class="chart-btn" data-chart-b64="{chart_b64}" title="Abrir gráfico de Vol. 1D (data pesquisada + 59 dias anteriores) em nova aba" onclick="openVolumeChartTab(this)">
              {chart_svg}
            </button>
          </td>
        </tr>
        """
        table_rows_html.append(tr_html)

    init_col_js = json.dumps(initial_sort_col)
    init_asc_js = "true" if initial_sort_asc else "false"

    full_html = f"""
    <!DOCTYPE html>
    <html lang="pt-BR">
    <head>
    <meta charset="utf-8" />
    <style>
      * {{ box-sizing: border-box; }}
      body {{
        margin: 0;
        padding: 0;
        font-family: "Source Sans Pro", -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        background: transparent;
        color: #fafafa;
      }}
      .table-wrap {{
        width: 100%;
        overflow-x: auto;
        border: 1px solid #2b313e;
        border-radius: 10px;
        background: #0e1117;
      }}
      table {{
        width: 100%;
        border-collapse: collapse;
        font-size: 13.5px;
        white-space: nowrap;
      }}
      thead th {{
        background: #161b22;
        color: #c9d1d9;
        font-weight: 600;
        text-align: left;
        padding: 10px 12px;
        border-bottom: 1px solid #30363d;
        position: sticky;
        top: 0;
        z-index: 2;
        user-select: none;
      }}
      thead th.num-col {{ text-align: right; }}
      thead th.sortable {{
        cursor: pointer;
        transition: background 0.15s ease, color 0.15s ease;
      }}
      thead th.sortable:hover {{
        background: #1f2630;
        color: #00b4d8;
      }}
      thead th.sortable.active-sort {{
        color: #00b4d8;
      }}
      .sort-arrow {{
        display: inline-block;
        margin-left: 5px;
        font-size: 11px;
        opacity: 0.85;
      }}
      tbody tr {{
        border-bottom: 1px solid #21262d;
        transition: background 0.15s ease;
      }}
      tbody tr:hover {{
        background: rgba(255, 255, 255, 0.04);
      }}
      tbody tr.auto-row td {{
        color: #e6edf3;
      }}
      tbody tr.user-row td {{
        color: #00b4d8;
        font-weight: 700;
        background: rgba(0, 180, 216, 0.06);
      }}
      td {{
        padding: 8px 12px;
        vertical-align: middle;
      }}
      td.num-col {{
        text-align: right;
        font-variant-numeric: tabular-nums;
      }}
      td.tools-col {{
        padding: 6px 10px;
      }}
      .action-group {{
        display: inline-flex;
        align-items: center;
        gap: 6px;
      }}
      .copy-box {{
        display: inline-flex;
        align-items: center;
        gap: 5px;
        background: #1c2128;
        color: inherit;
        border: 1px solid #373e47;
        border-radius: 6px;
        padding: 4px 8px;
        font-size: 12px;
        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
        cursor: pointer;
        transition: all 0.15s ease;
      }}
      .copy-box:hover {{
        border-color: #00b4d8;
        background: #222832;
      }}
      .copy-box.copied {{
        border-color: #10b981;
        color: #10b981;
      }}
      .icon-link, .chart-btn {{
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 26px;
        height: 26px;
        border-radius: 6px;
        background: #1c2128;
        border: 1px solid #30363d;
        text-decoration: none;
        cursor: pointer;
        padding: 0;
        transition: all 0.15s ease;
      }}
      .icon-link:hover, .chart-btn:hover {{
        border-color: #58a6ff;
        background: #262c36;
        transform: translateY(-1px);
      }}
      td.last-col {{
        text-align: left;
        padding-left: 10px;
        width: 56px;
      }}
    </style>
    </head>
    <body>
      <div class="table-wrap">
        <table id="poolsTable">
          <thead>
            <tr>
              <th class="num-col">rank</th>
              <th>Copiar / Links</th>
              <th>par de tokens</th>
              <th>rede</th>
              <th>versão</th>
              <th class="num-col">taxa</th>
              <th class="num-col sortable" data-sort-key="est_apr_pct" title="Clique para ordenar por APR (crescente / decrescente)" onclick="toggleSort('est_apr_pct')">APR<span class="sort-arrow"></span></th>
              <th class="num-col sortable" data-sort-key="est_daily_fee_pct" title="Clique para ordenar por est. dia(%) (crescente / decrescente)" onclick="toggleSort('est_daily_fee_pct')">est. dia(%)<span class="sort-arrow"></span></th>
              <th class="num-col sortable" data-sort-key="tvl_usd" title="Clique para ordenar por TVL (crescente / decrescente)" onclick="toggleSort('tvl_usd')">TVL<span class="sort-arrow"></span></th>
              <th class="num-col sortable" data-sort-key="vol_24h_usd" title="Clique para ordenar por vol. 1D (crescente / decrescente)" onclick="toggleSort('vol_24h_usd')">vol. 1D<span class="sort-arrow"></span></th>
              <th>Hist. Vol</th>
            </tr>
          </thead>
          <tbody id="poolsTbody">
            {''.join(table_rows_html)}
          </tbody>
        </table>
      </div>
      <script>
        let currentSortKey = {init_col_js};
        let currentSortAsc = {init_asc_js};

        function updateHeaderArrows() {{
          document.querySelectorAll('thead th.sortable').forEach(th => {{
            const key = th.getAttribute('data-sort-key');
            const arrow = th.querySelector('.sort-arrow');
            if (key === currentSortKey) {{
              th.classList.add('active-sort');
              arrow.textContent = currentSortAsc ? '▲' : '▼';
            }} else {{
              th.classList.remove('active-sort');
              arrow.textContent = '⇅';
            }}
          }});
        }}

        function applySort(sortKey, ascending) {{
          const tbody = document.getElementById('poolsTbody');
          const rows = Array.from(tbody.querySelectorAll('tr'));
          rows.sort((a, b) => {{
            const va = parseFloat(a.getAttribute('data-' + sortKey) || '0');
            const vb = parseFloat(b.getAttribute('data-' + sortKey) || '0');
            return ascending ? (va - vb) : (vb - va);
          }});
          rows.forEach((tr, idx) => {{
            const rankCell = tr.querySelector('.rank-cell');
            if (rankCell) rankCell.textContent = String(idx + 1);
            tbody.appendChild(tr);
          }});
          currentSortKey = sortKey;
          currentSortAsc = ascending;
          updateHeaderArrows();
        }}

        function toggleSort(sortKey) {{
          if (currentSortKey === sortKey) {{
            applySort(sortKey, !currentSortAsc);
          }} else {{
            applySort(sortKey, false);
          }}
        }}

        updateHeaderArrows();

        function copyPoolAddress(btn) {{
          const addr = btn.getAttribute('data-addr');
          const lbl = btn.querySelector('.copy-label');
          const origText = lbl.textContent;

          function markCopied() {{
            btn.classList.add('copied');
            lbl.textContent = 'Copiado!';
            setTimeout(() => {{
              btn.classList.remove('copied');
              lbl.textContent = origText;
            }}, 1400);
          }}

          // Fallback imediato compatível com iframes restritos do Brave Browser
          if (navigator.clipboard && window.isSecureContext) {{
            navigator.clipboard.writeText(addr).then(markCopied).catch(() => fallbackCopy(addr, markCopied));
          }} else {{
            fallbackCopy(addr, markCopied);
          }}
        }}

        function fallbackCopy(text, cb) {{
          const ta = document.createElement('textarea');
          ta.value = text;
          ta.setAttribute('readonly', '');
          ta.style.position = 'fixed';
          ta.style.left = '-9999px';
          document.body.appendChild(ta);
          ta.select();
          ta.setSelectionRange(0, text.length);
          try {{
            document.execCommand('copy');
            cb();
          }} catch (e) {{}}
          document.body.removeChild(ta);
        }}

        function decodeUtf8Base64(b64) {{
          const binStr = atob(b64);
          const bytes = new Uint8Array(binStr.length);
          for (let i = 0; i < binStr.length; i++) {{
            bytes[i] = binStr.charCodeAt(i);
          }}
          return new TextDecoder('utf-8').decode(bytes);
        }}

        function openVolumeChartTab(btn) {{
          const b64 = btn.getAttribute('data-chart-b64');
          if (!b64) return;
          const htmlContent = decodeUtf8Base64(b64);
          const blob = new Blob([htmlContent], {{ type: 'text/html;charset=utf-8' }});
          const blobUrl = URL.createObjectURL(blob);
          const win = window.open(blobUrl, '_blank');
          if (!win) {{
            const fallbackWin = window.open('', '_blank');
            if (fallbackWin) {{
              fallbackWin.document.open();
              fallbackWin.document.write(htmlContent);
              fallbackWin.document.close();
            }}
          }}
        }}
      </script>
    </body>
    </html>
    """

    estimated_height = min(1050, max(220, 62 + len(rows) * 41))
    components.html(full_html, height=estimated_height, scrolling=True)


# ==============================================================================
# 4. ESTADO DE SESSÃO E REINÍCIO DE ANÁLISE (VERSÃO 15)
# ==============================================================================

SORT_COLUMN_OPTIONS: Dict[str, str] = {
    "est_apr_pct": "APR (%)",
    "est_daily_fee_pct": "est. dia (%)",
    "tvl_usd": "TVL (USD)",
    "vol_24h_usd": "vol. 1D (USD)",
}

SORT_DIRECTION_OPTIONS: Dict[str, bool] = {
    "Decrescente (Maior → Menor)": False,
    "Crescente (Menor → Maior)": True,
}

DEFAULT_CRITERIA = {
    "chains": list(SUPPORTED_CHAINS),
    "versions": list(SUPPORTED_VERSIONS),
    "exclude_fiat": False,
    "exclude_memecoins": False,
    "exclude_rwa": False,
    "custom_excluded": "",
    "user_pools_committed": "",
    "user_pools_draft": "",
    "range_width_pct": 15,
    "min_tvl_usd": 5_000.0,
    "sort_by_col": "est_apr_pct",
    "sort_dir_label": "Decrescente (Maior → Menor)",
    "analysis_run_id": 1,
    "thegraph_api_key": "",
    "custom_subgraph_url": "",
}


def init_session_state() -> None:
    for key, val in DEFAULT_CRITERIA.items():
        if key not in st.session_state:
            st.session_state[key] = list(val) if isinstance(val, list) else val


def reset_analysis_state() -> None:
    for key, val in DEFAULT_CRITERIA.items():
        if key == "analysis_run_id":
            st.session_state[key] = st.session_state.get(key, 1) + 1
        else:
            st.session_state[key] = list(val) if isinstance(val, list) else val
    if "selected_date_widget" in st.session_state:
        del st.session_state["selected_date_widget"]


def trigger_recalculation() -> None:
    st.session_state["analysis_run_id"] = st.session_state.get("analysis_run_id", 1) + 1


# ==============================================================================
# 5. INTERFACE STREAMLIT (VERSÃO 15 — COMPATÍVEL COM BRAVE BROWSER)
# ==============================================================================

st.set_page_config(
    page_title="Uniswap Yield Explorer v15 — Top 20 APR Real On-Chain (BNB, Robinhood & OP)",
    page_icon="📊",
    layout="wide",
)

init_session_state()

st.title("📊 Uniswap Yield Explorer v15 — Top 20 Pools por APR (BNB, Robinhood & OP)")
st.caption(
    "Consulta on-chain real das 20 pools de maior APR na Uniswap (v3 e v4) nas redes BNB, Robinhood e OP, "
    "com filtro para eliminar tokens RWA (NVDA, AAPL, TSLA, SPY, PAXG, USDY, etc.), ordenação crescente/decrescente "
    "por APR, est. dia(%), TVL e vol. 1D, entrada dedicada compatível com Brave Browser para até 5 pools do usuário e gráfico de Vol. 1D (60 dias)."
)

# --- SIDEBAR ESQUERDA ---
with st.sidebar:
    st.header("⚙️ Configurações da Busca")

    btn_col1, btn_col2 = st.columns(2)
    with btn_col1:
        if st.button("🔄 Recalcular", use_container_width=True):
            st.cache_data.clear()
            trigger_recalculation()
            st.rerun()
    with btn_col2:
        if st.button("🧹 Reiniciar", use_container_width=True):
            reset_analysis_state()
            st.rerun()

    st.divider()

    # Formulário explícito para garantir envio confiável no Brave / Chromium
    # (funciona tanto com botão "Buscar Pools" quanto pressionando Enter no campo)
    st.subheader("🔎 Pools do Usuário (até 5)")
    with st.form(key="brave_safe_user_pools_form", clear_on_submit=False):
        user_pools_form_val = st.text_area(
            "Endereços hexadecimais (separados por ;)",
            value=st.session_state.get("user_pools_committed", ""),
            height=82,
            placeholder="0xCcb5E080...B9db; 0x0f338Ec1...EA6",
            help=(
                "Cole até 5 endereços hexadecimais (0x... até 66 caracteres) ou URLs da Uniswap/DexScreener, "
                "separados por ponto e vírgula (;), vírgula ou quebra de linha, e clique em 'Aplicar Pools'."
            ),
        )
        form_c1, form_c2 = st.columns([1.4, 1.0])
        with form_c1:
            submitted_user_pools = st.form_submit_button("✅ Aplicar Pools", use_container_width=True)
        with form_c2:
            cleared_user_pools = st.form_submit_button("✖️ Limpar", use_container_width=True)

    if submitted_user_pools:
        st.session_state["user_pools_committed"] = sanitize_user_input_text(user_pools_form_val)
        trigger_recalculation()
        st.rerun()
    elif cleared_user_pools:
        st.session_state["user_pools_committed"] = ""
        trigger_recalculation()
        st.rerun()

    user_pools_raw = st.session_state.get("user_pools_committed", "")

    st.divider()

    selected_chains = st.multiselect(
        "Redes (BNB, Robinhood e OP)",
        options=SUPPORTED_CHAINS,
        key="chains",
        format_func=lambda x: CHAIN_LABELS.get(x, x.upper()),
        on_change=trigger_recalculation,
    )

    selected_versions = st.multiselect(
        "Versões Uniswap (v3 e v4)",
        options=SUPPORTED_VERSIONS,
        key="versions",
        format_func=lambda x: x.upper(),
        on_change=trigger_recalculation,
    )

    st.subheader("🧹 Filtros de Tokens")
    exclude_fiat = st.checkbox(
        "🚫 Eliminar moedas fiduciárias (USDC, USDT, USDG, etc.)",
        key="exclude_fiat",
        on_change=trigger_recalculation,
    )

    exclude_memecoins = st.checkbox(
        "🐸 Eliminar memecoins",
        key="exclude_memecoins",
        on_change=trigger_recalculation,
    )

    exclude_rwa = st.checkbox(
        "🏛️ Eliminar tokens associados a RWA (NVDA, AAPL, TSLA, SPY, PAXG, USDY, etc.)",
        key="exclude_rwa",
        on_change=trigger_recalculation,
    )

    custom_excluded_raw = st.text_input(
        "Excluir tokens específicos (vírgula)",
        key="custom_excluded",
        placeholder="Ex: TEST, XYZ",
        on_change=trigger_recalculation,
    )
    custom_excluded_tokens: Set[str] = {
        sanitize_user_input_text(t).upper()
        for t in sanitize_user_input_text(custom_excluded_raw).split(",")
        if sanitize_user_input_text(t)
    }

    st.divider()
    st.subheader("↕️ Ordenação da Tabela")
    sort_by_col = st.selectbox(
        "Ordenar por coluna",
        options=list(SORT_COLUMN_OPTIONS.keys()),
        key="sort_by_col",
        format_func=lambda k: SORT_COLUMN_OPTIONS[k],
    )
    sort_dir_label = st.radio(
        "Sentido da ordenação",
        options=list(SORT_DIRECTION_OPTIONS.keys()),
        key="sort_dir_label",
    )
    sort_ascending = SORT_DIRECTION_OPTIONS[sort_dir_label]

    st.divider()
    range_width_pct = st.slider(
        "Largura da Faixa Concentrada (±%)",
        min_value=1,
        max_value=50,
        key="range_width_pct",
        step=1,
        on_change=trigger_recalculation,
    ) / 100.0

    min_tvl_usd = st.number_input(
        "TVL Mínimo (USD)",
        min_value=1_000.0,
        max_value=50_000_000.0,
        key="min_tvl_usd",
        step=5_000.0,
        format="%.2f",
        on_change=trigger_recalculation,
    )

    with st.expander("🌐 Subgraph / API Key & CSV (opcional)"):
        thegraph_api_key = st.text_input(
            "The Graph API Key",
            key="thegraph_api_key",
            type="password",
            placeholder="Opcional",
        )
        custom_subgraph_url = st.text_input(
            "Endpoint Subgraph Customizado",
            key="custom_subgraph_url",
            placeholder="https://gateway.thegraph.com/api/...",
        )
        uploaded_csv = st.file_uploader(
            "Carregar historico_pools.csv (opcional)",
            type=["csv"],
        )

if not selected_chains:
    st.warning("Selecione pelo menos uma rede (BNB, Robinhood ou OP) na barra lateral.")
    st.stop()

if uploaded_csv is not None:
    df_raw = pd.read_csv(uploaded_csv)
    snapshots = load_snapshots_from_df(df_raw)
    active_sources = [f"CSV carregado ({uploaded_csv.name})"]
else:
    with st.spinner("Consultando pools reais da Uniswap (v3 e v4) nas redes BNB, Robinhood e OP..."):
        snapshots, active_sources = load_real_uniswap_universe(
            chains_tuple=tuple(selected_chains),
            thegraph_api_key=thegraph_api_key,
            custom_subgraph_url=custom_subgraph_url,
        )

snapshots = [s for s in snapshots if s.version in SUPPORTED_VERSIONS and s.chain in SUPPORTED_CHAINS]
all_base_dates = sorted({s.date for s in snapshots})
if not all_base_dates:
    st.error("Não foi possível obter pools reais das APIs on-chain neste momento. Tente clicar em 'Recalcular'.")
    st.stop()

active_blocklist: Set[str] = set(custom_excluded_tokens)
if exclude_fiat:
    active_blocklist |= FIAT_STABLE_TOKENS
if exclude_memecoins:
    active_blocklist |= MEMECOIN_TOKENS

filtered_snaps = [
    s for s in snapshots
    if s.chain in selected_chains
    and s.version in selected_versions
    and (not active_blocklist or not pair_contains_tokens(s.pair, active_blocklist))
    and (not exclude_rwa or not pair_contains_rwa(s.pair))
]

if not filtered_snaps:
    st.warning("Nenhuma pool encontrada com os filtros selecionados. Clique em 'Reiniciar' na barra lateral.")
    st.stop()

available_dates = sorted({s.date for s in filtered_snaps})
selected_date = st.sidebar.selectbox(
    "Data Pesquisada",
    options=available_dates,
    index=len(available_dates) - 1,
    key="selected_date_widget",
    on_change=trigger_recalculation,
)

# --- PROCESSAMENTO DOS ATÉ 5 ENDEREÇOS HEXADECIMAIS DO USUÁRIO ---
base_pools_by_chain_addr: Dict[Tuple[str, str], List[DailyPoolSnapshot]] = {}
base_pools_by_addr_only: Dict[str, List[DailyPoolSnapshot]] = {}
for s in snapshots:
    n_addr = normalize_hex_address(s.pool_id)
    base_pools_by_chain_addr.setdefault((s.chain, n_addr), []).append(s)
    base_pools_by_addr_only.setdefault(n_addr, []).append(s)

valid_user_addrs, invalid_user_chunks, exceeded_limit = parse_user_pool_addresses(user_pools_raw, max_items=5)

if exceeded_limit:
    st.warning("Foram informados mais de 5 endereços. Apenas os **5 primeiros** serão considerados.")

for idx_u, bad_chunk in enumerate(invalid_user_chunks, start=1):
    st.error(
        f"Entrada inválida (`{bad_chunk}`). "
        f"Informe endereços hexadecimais começando com `0x` (até 66 caracteres) separados por `;`."
    )

fetched_custom_snaps_by_key: Dict[Tuple[str, str], List[DailyPoolSnapshot]] = {}
user_resolved_keys: List[Tuple[str, str]] = []

for norm_a in valid_user_addrs:
    with st.spinner(f"Buscando pool {norm_a[:10]}... nas redes BNB, Robinhood e OP..."):
        found_chain, real_snaps, origin_label, tried_endpoints = find_pool_across_supported_chains(
            pool_address=norm_a,
            preferred_chains=selected_chains,
            base_pools_by_chain_addr=base_pools_by_chain_addr,
            base_pools_by_addr_only=base_pools_by_addr_only,
            thegraph_api_key=thegraph_api_key,
            custom_subgraph_url=custom_subgraph_url,
        )
    if found_chain and real_snaps:
        fetched_custom_snaps_by_key[(found_chain, norm_a)] = sorted(real_snaps, key=lambda x: x.date)
        user_resolved_keys.append((found_chain, norm_a))
        sample_p = real_snaps[-1]
        st.success(
            f"Pool `{norm_a}` localizada em **{CHAIN_LABELS.get(found_chain, found_chain.upper())}** "
            f"(**{sample_p.pair}** • {sample_p.version.upper()}) via {origin_label}."
        )
    else:
        st.error(
            f"Pool `{norm_a}` não encontrada nas redes **BNB, Robinhood ou OP**."
        )
        if tried_endpoints:
            with st.expander(f"🔎 Diagnóstico — Endpoints testados para {norm_a[:12]}..."):
                for t in tried_endpoints:
                    st.markdown(f"- {t}")

# --- RANKING DAS 20 POOLS DE MAIOR APR NA DATA PESQUISADA ---
grouped: Dict[Tuple[str, str], List[DailyPoolSnapshot]] = {}
for s in filtered_snaps:
    grouped.setdefault((s.chain, normalize_hex_address(s.pool_id)), []).append(s)

evaluated_rows: List[Dict] = []
fallback_rows: List[Dict] = []

for (_, _), p_snaps in grouped.items():
    res_strict = evaluate_pool_on_date(
        p_snaps,
        as_of_date=selected_date,
        min_tvl_usd=float(min_tvl_usd),
        range_width_pct=range_width_pct,
        is_user_added=False,
    )
    if res_strict:
        evaluated_rows.append(res_strict)
    else:
        res_any_tvl = evaluate_pool_on_date(
            p_snaps,
            as_of_date=selected_date,
            min_tvl_usd=0.0,
            range_width_pct=range_width_pct,
            is_user_added=False,
        )
        if res_any_tvl:
            fallback_rows.append(res_any_tvl)

evaluated_rows.sort(key=lambda r: r["est_apr_pct"], reverse=True)
fallback_rows.sort(key=lambda r: r["est_apr_pct"], reverse=True)

top20_rows = evaluated_rows[:20]
if len(top20_rows) < 20 and fallback_rows:
    needed = 20 - len(top20_rows)
    top20_rows.extend(fallback_rows[:needed])
    top20_rows.sort(key=lambda r: r["est_apr_pct"], reverse=True)

# Integração das até 5 pools do usuário (destacadas em outra cor)
auto_keys_set: Set[Tuple[str, str]] = {(r["chain"], normalize_hex_address(r["pool_id"])) for r in top20_rows}
user_keys_set: Set[Tuple[str, str]] = set(user_resolved_keys)

for row in top20_rows:
    if (row["chain"], normalize_hex_address(row["pool_id"])) in user_keys_set:
        row["is_user_added"] = True

extra_user_rows: List[Dict] = []
for key_pair in user_resolved_keys:
    if key_pair not in auto_keys_set:
        p_snaps = fetched_custom_snaps_by_key.get(key_pair, [])
        if p_snaps:
            eval_custom = evaluate_pool_on_date(
                p_snaps,
                as_of_date=selected_date,
                min_tvl_usd=0.0,
                range_width_pct=range_width_pct,
                is_user_added=True,
            )
            if eval_custom:
                extra_user_rows.append(eval_custom)

combined_rows: List[Dict] = list(top20_rows) + extra_user_rows

# Ordena as linhas exibidas pelo critério escolhido (APR, est. dia(%), TVL ou vol. 1D)
combined_rows.sort(key=lambda r: float(r.get(sort_by_col, 0.0)), reverse=not sort_ascending)

# Histórico completo de 60 dias (data da pesquisa + 59 dias anteriores) para TODAS as linhas exibidas
vol_history_by_pool: Dict[Tuple[str, str], List[Tuple[str, float]]] = {}
with st.spinner("Carregando histórico diário de 60 dias (data pesquisada + 59 dias anteriores) das pools exibidas..."):
    for row in combined_rows:
        k = (row["chain"], normalize_hex_address(row["pool_id"]))
        base_s = fetched_custom_snaps_by_key.get(k) or grouped.get(k) or []
        vol_history_by_pool[k] = build_complete_60d_series_for_pool(
            chain=row["chain"],
            pool_id=row["pool_id"],
            as_of_date=selected_date,
            existing_snaps=base_s,
            vol_on_date=float(row["vol_24h_usd"]),
            pair_name=row["pair"],
            version=row["version"],
            fee_tier=float(row["fee_pct"]) / 100.0,
            tvl_usd=float(row["tvl_usd"]),
            thegraph_api_key=thegraph_api_key,
            custom_subgraph_url=custom_subgraph_url,
        )

# --- RESUMO E SAÍDA PRINCIPAL (APENAS TABELA) ---
sources_summary = ", ".join(active_sources) if active_sources else "On-Chain APIs"
sort_summary = f"{SORT_COLUMN_OPTIONS[sort_by_col]} ({'Crescente' if sort_ascending else 'Decrescente'})"
st.info(
    f"**Data Pesquisada:** `{selected_date}` | **Ordenação:** `{sort_summary}` | "
    f"**Redes Ativas:** `{', '.join(CHAIN_LABELS[c] for c in selected_chains)}` | "
    f"**Pools Exibidas:** `{len(combined_rows)}` ({len(top20_rows)} Top APR + {len(extra_user_rows)} do usuário) | "
    f"**Fontes:** `{sources_summary}`"
)

st.caption(
    "Legenda: linhas em **ciano vibrante (`#00B4D8`)** indicam pools adicionadas pelo usuário. "
    "Clique diretamente nos cabeçalhos **APR**, **est. dia(%)**, **TVL** ou **vol. 1D** (ou use o menu lateral) para alternar a ordem crescente/decrescente."
)

if combined_rows:
    render_results_table_with_actions(
        rows=combined_rows,
        as_of_date=selected_date,
        vol_history_by_pool=vol_history_by_pool,
        initial_sort_col=sort_by_col,
        initial_sort_asc=sort_ascending,
    )
else:
    st.warning("Nenhuma pool encontrada para os critérios selecionados.")
