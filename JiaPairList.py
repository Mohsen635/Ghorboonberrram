import logging
import httpx
from typing import Dict, List, Any
from freqtrade.pairlists.IPairList import IPairList
from freqtrade.plugins.pairlists import PairList
import time

logger = logging.getLogger(__name__)

class JiaPairList(IPairList):
    """
    This class is our SmartScout, rewritten for Freqtrade. 
    It scans the market (via CoinGecko in this version) and provides 
    a hotlist of potential pairs based on volume and recent price change.
    """

    # We want to refresh the pairlist less frequently, as it's a heavy API call
    is_global = True 
    refresh_period = 3600  # Refresh every 1 hour (3600 seconds)

    # Initialize with the base PairList configuration
    def __init__(self, exchange, pairlistmanager, config, pairlistconfig, pairlist_pos) -> None:
        super().__init__(exchange, pairlistmanager, config, pairlistconfig, pairlist_pos)
        self.api_url = "https://api.coingecko.com/api/v3"
        self._stake_currency = config.get('stake_currency', 'USDT')
        logger.info(f"JiaPairList initialized. Stake currency: {self._stake_currency}")

    def short_desc(self) -> str:
        """Description of the pairlist"""
        return "Jia's Smart Scout - Finding hot pairs with volume and volatility analysis."

    # --- Core PairList Function ---
    def fetch_pairlist(self, timeframe: str) -> List[str]:
        """
        The main function to retrieve the list of pairs.
        """
        # 1. Check Cache
        hot_list = self.pairlistmanager.get_cached_pairlist(self.name)
        if hot_list:
            logger.info(f"Smart Scout: Using cached hotlist with {len(hot_list)} pairs.")
            return hot_list

        # 2. Start Scanning (The Scout Logic)
        logger.info("Smart Scout (JiaPairList) has started scanning the market...")
        
        # Parameters for CoinGecko API to get the top 250 coins over 4 pages (4 * 250 = 1000)
        # We also request 1h and 24h price change data.
        params = { 
            'vs_currency': 'usd', 
            'order': 'market_cap_desc', 
            'per_page': 250, 
            'page': 1,
            'price_change_percentage': '1h,24h' #
        }
        hot_candidates = []
        
        # Use synchronous httpx client for simplicity in this method (Freqtrade often runs in a thread)
        try:
            with httpx.Client(timeout=30) as client:
                for page in range(1, 5): # Scan pages 1 to 4 (Top 1000 coins)
                    params['page'] = page
                    response = client.get(
                        f"{self.api_url}/coins/markets",
                        params=params, 
                        timeout=20
                    )
                    response.raise_for_status()
                    data = response.json()
                    
                    if not data: # Stop if API returns no data for a page
                        break 
                        
                    for coin in data:
                        score = self._calculate_hotness_score(coin)
                        
                        if score >= 60: # Only keep coins with a score of 60 or higher
                            symbol = f"{coin['symbol'].upper()}/{self._stake_currency}"
                            # Freqtrade uses the format BTC/USDT, not BTCUSDT
                            hot_candidates.append({'symbol': symbol, 'score': score})
                            
                    time.sleep(1) # Be polite to the CoinGecko API

        except Exception as e:
            logger.error(f"Error in Smart Scout API call: {e}")
            # Fallback list for emergencies
            return [f"BTC/{self._stake_currency}", f"ETH/{self._stake_currency}"]

        # 3. Sort and Limit
        hot_candidates.sort(key=lambda x: x['score'], reverse=True) # Sort by score
        
        # Take the top 150 pairs
        final_hot_list = [item['symbol'] for item in hot_candidates[:150]]
        
        logger.info(f"Smart Scout identified {len(final_hot_list)} hot pairs! Caching results.")

        # 4. Cache and Return
        self.pairlistmanager.set_cached_pairlist(self.name, final_hot_list, self.refresh_period) #
        
        return final_hot_list

    # --- Scoring Logic ---
    def _calculate_hotness_score(self, coin_data: Dict) -> float:
        """
        Calculates a score based on volume and 1h/24h price changes.
        This logic is based on our previous Replit code.
        """
        score = 0
        
        # Get data with default 0 if missing
        volume = coin_data.get('total_volume', 0) #
        change1h = coin_data.get('price_change_percentage_1h_in_currency', 0) or 0 #
        change24h = coin_data.get('price_change_percentage_24h_in_currency', 0) or 0 # We use 24h as a substitute for 4h
        
        # --- Volume Boost (from our research) ---
        if volume > 100_000_000: # Over 100 million USD volume
            score += 40
        elif volume > 20_000_000: # Over 20 million USD volume
            score += 25
            
        # --- Volatility/Trend Boost ---
        # 1-hour change magnitude
        if abs(change1h) > 5: # High volatility
            score += 35
        elif abs(change1h) > 2: # Moderate volatility
            score += 20
        
        # 24-hour change magnitude (for confirming overall interest)
        if abs(change24h) > 20:
            score += 10
            
        # Positive short-term trend confirmation
        if change1h > 0 and change24h > 0: # Both short and medium term are positive
            score += 10
            
        # Ensure score does not exceed 100
        return min(100, score)


# --------------------------------
