# pragma once
# coding=utf-8
# --- Do not remove these libs ---
from freqtrade.strategy import IStrategy
from pandas import DataFrame
from typing import Dict, List
import pandas_ta as ta
import numpy as np
from datetime import datetime, timedelta
from functools import reduce
from pandas.core.series import Series

# --------------------------------

# --- Custom Strategy settings ---

class JiaUltimateStrategy(IStrategy):
    """
    JiaUltimateStrategy for Freqtrade
    
    This strategy integrates all our powerful research and findings.
    - Multi-Timeframe (1h EMA for long-term trend)
    - Core Indicators (RSI, MACD, BBands)
    - Volume Analysis
    
    (Note: The Reversal Hunter and Whale Hunter logic will be added later.)
    """

    # Strategy interface version - We use the latest version
    INTERFACE_VERSION = 3 #

    # Run "populate_indicators()" only for new candles
    process_only_new_candles = True #

    # These values can be overridden in the config.
    use_exit_signal = True #
    exit_profit_only = False #
    ignore_roi_if_entry_signal = False #

    # Minimal ROI table
    minimal_roi = { #
        "60": 0.02,
        "30": 0.04,
        "0": 0.08
    }

    # Stoploss
    stoploss = -0.10 # 10% stoploss

    # Timeframe
    timeframe = '5m' #

    # Number of candles the strategy requires before producing valid signals
    startup_candle_count: int = 200 #

    # --- Section 1: Populate Indicators (The Brain) --- #
    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Calculate all indicators for our strategy
        """

        # --- 1. Multi-Timeframe Analysis (from our research) ---
        # Get 1-hour timeframe data
        dataframe_1h = self.dp.resample_to_interval(dataframe, '1h', self.timeframe) #
        
        # Calculate long-term EMA on the 1-hour timeframe to detect the main trend
        dataframe_1h['ema_200'] = ta.ema(dataframe_1h['close'], length=200) #
        
        # Merge the long-term indicator with the main (5m) timeframe dataframe
        dataframe = self.dp.merge_informative_pair(dataframe, dataframe_1h, self.timeframe, '1h', ffill=True) #

        # --- 2. Optimal Indicator Calculation with Strategy Class (from pandas-ta research) ---
        jia_core_indicators = ta.Strategy( #
            name="JiaCoreIndicators",
            description="RSI, MACD, BBands, and Volume analysis.",
            ta=[
                {"kind": "rsi", "length": 14}, #
                {"kind": "macd", "fast": 12, "slow": 26, "signal": 9}, #
                {"kind": "bbands", "length": 20, "std": 2}, #
                # Calculate the moving average of volume for volume analysis
                {"kind": "sma", "close": "volume", "alias": "volume_sma", "length": 20}, #
            ]
        )
        # Apply the strategy to the main dataframe
        dataframe.ta.strategy(jia_core_indicators) #
        
        return dataframe

    # --- Section 2: Entry (Buy) Signal Logic ---
    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Based on the indicators, define the entry signal.
        """
        conditions = []
        
        # Condition 1: Long-term trend must be bullish (price > 200-hour EMA)
        # This prevents buying into a strong overall downtrend.
        conditions.append(dataframe['close'] > dataframe['ema_200_1h']) #
        
        # Condition 2: Short-term buy signal (RSI in oversold territory)
        conditions.append(dataframe['rsi'] < 35) #

        # Condition 3: Volume must confirm the signal (Volume Analysis)
        # Volume must be higher than its 20-period Simple Moving Average.
        conditions.append(dataframe['volume'] > dataframe['volume_sma']) #
        
        # Condition 4: Price should be near or below the lower Bollinger Band
        # This confirms the price is currently suppressed (good for a buy).
        conditions.append(dataframe['close'] < dataframe['BBL_20_2.0']) #

        # If all conditions are met, set the entry signal
        if conditions:
            dataframe.loc[
                Series(conditions).all(axis=0), #
                'enter_long'] = 1
                
        return dataframe

    # --- Section 3: Exit (Sell) Signal Logic ---
    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        """
        Based on the indicators, define the exit signal.
        """
        conditions = []
        
        # Condition 1: If RSI reaches the overbought zone, sell.
        conditions.append(dataframe['rsi'] > 75) #

        # If all conditions are met, set the exit signal
        if conditions:
            dataframe.loc[
                Series(conditions).all(axis=0), #
                'exit_long'] = 1
                
        return dataframe
# --------------------------------
