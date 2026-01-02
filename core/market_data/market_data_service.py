"""
Central market data service for the trading system.

Orchestrates data fetching, validation, storage, and retrieval.
Provides clean interface for strategy engine and backtesting.
"""

from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

import pandas as pd
from sqlalchemy.orm import Session

from ..database import db_manager
from ..models.market_data import MarketData, Indicators
from .data_provider import DataProvider
from .data_factory import DataProviderFactory
from .data_validator import DataValidator


class MarketDataService:
    """
    Centralized market data management service.

    Responsibilities:
    - Fetch data from external providers
    - Validate and clean data
    - Store data in database
    - Provide data to strategy and backtesting engines
    - Monitor data quality
    """

    def __init__(self, data_provider: Optional[DataProvider] = None):
        """
        Initialize market data service.

        Args:
            data_provider: Data provider instance (defaults to configured provider)
        """
        self.data_provider = data_provider or DataProviderFactory.get_data_provider()
        self.validator = DataValidator()

    def fetch_and_store_historical_data(
        self,
        symbol: str,
        start_date: datetime,
        end_date: datetime,
        interval: str = "5m",
        validate: bool = True,
    ) -> dict:
        """
        Fetch historical data and store in database.

        Args:
            symbol: Trading symbol
            start_date: Start date for data
            end_date: End date for data
            interval: Data interval ('5m', '1h', '1d')
            validate: Whether to validate data before storage

        Returns:
            dict: Operation result with statistics
        """
        result = {
            'symbol': symbol,
            'success': False,
            'rows_fetched': 0,
            'rows_stored': 0,
            'errors': [],
            'validation_report': None
        }

        try:
            # Fetch data from provider
            print(f"📊 Fetching {interval} data for {symbol} from {start_date} to {end_date}")
            raw_data = self.data_provider.get_historical_data(
                symbol, start_date, end_date, interval
            )

            if raw_data.empty:
                result['errors'].append('No data received from provider')
                return result

            result['rows_fetched'] = len(raw_data)

            # Validate data if requested
            if validate:
                clean_data, validation_report = self.validator.validate_dataframe(raw_data)
                result['validation_report'] = validation_report

                if not validation_report['validation_passed']:
                    result['errors'].append('Data validation failed')
                    return result

                data_to_store = clean_data
            else:
                data_to_store = raw_data

            # Store in database
            rows_stored = self._store_market_data(data_to_store, symbol, interval)
            result['rows_stored'] = rows_stored
            result['success'] = rows_stored > 0

            if result['success']:
                print(f"✅ Stored {rows_stored} rows for {symbol}")
            else:
                result['errors'].append('Failed to store data in database')

        except Exception as e:
            result['errors'].append(f'Error fetching data: {str(e)}')

        return result

    def save_realtime_tick(self, market_data: MarketData) -> bool:
        """
        Save real-time market data tick to database with OHLC aggregation.
        
        If a candle exists for the same timestamp (minute), update High/Low/Close/Volume.
        otherwise create new.

        Args:
            market_data: MarketData object (tick data)

        Returns:
            bool: True if saved successfully
        """
        try:
            with db_manager.get_session() as session:
                # Ensure timestamp is floored to the appropriate interval
                timeframe = getattr(market_data, 'timeframe', '1m')
                ts = market_data.timestamp.replace(second=0, microsecond=0)
                
                if timeframe == '5m':
                    ts = ts.replace(minute=(ts.minute // 5) * 5)
                elif timeframe == '15m':
                    ts = ts.replace(minute=(ts.minute // 15) * 15)
                elif timeframe == '1h':
                    ts = ts.replace(minute=0)
                # Add more intervals as needed
                
                # Check if record already exists
                existing = session.query(MarketData).filter(
                    MarketData.symbol == market_data.symbol,
                    MarketData.timestamp == ts,
                    MarketData.timeframe == getattr(market_data, 'timeframe', '1m')
                ).first()

                if existing:
                    # Update OHLC - standard aggregation
                    existing.high = max(existing.high, market_data.high)
                    existing.low = min(existing.low, market_data.low)
                    existing.close = market_data.close  # Latest price is close
                    existing.volume = market_data.volume # Store latest known volume (cumulative)
                    
                else:
                    # Create new record - align timestamp
                    market_data.timestamp = ts
                    session.merge(market_data)
                
                session.commit()
            return True
        except Exception as e:
            print(f"Error saving realtime tick: {e}")
            return False

    def _store_market_data(self, df: pd.DataFrame, symbol: str, interval: str) -> int:
        """
        Store market data in database.

        Args:
            df: DataFrame with validated market data
            symbol: Trading symbol
            interval: Data interval

        Returns:
            int: Number of rows stored
        """
        if df.empty:
            return 0

        rows_stored = 0

        with db_manager.get_session() as session:
            for _, row in df.iterrows():
                # Check if record already exists
                existing = session.query(MarketData).filter(
                    MarketData.symbol == symbol,
                    MarketData.timestamp == row['timestamp'],
                    MarketData.timeframe == interval
                ).first()

                if existing:
                    # Update existing record
                    existing.open = row['open']
                    existing.high = row['high']
                    existing.low = row['low']
                    existing.close = row['close']
                    existing.volume = row['volume']
                else:
                    # Create new record
                    market_data = MarketData(
                        symbol=symbol,
                        timestamp=row['timestamp'],
                        timeframe=interval,
                        open=row['open'],
                        high=row['high'],
                        low=row['low'],
                        close=row['close'],
                        volume=row['volume']
                    )
                    session.add(market_data)

                rows_stored += 1

            session.commit()

        return rows_stored

    def get_historical_data(
        self,
        symbol: str,
        start_date: datetime,
        end_date: datetime,
        interval: str = "5m",
        from_database: bool = True
    ) -> pd.DataFrame:
        """
        Get historical data for analysis.

        Args:
            symbol: Trading symbol
            start_date: Start date
            end_date: End date
            interval: Data interval
            from_database: If True, fetch from database; else from provider

        Returns:
            pd.DataFrame: Historical OHLCV data
        """
        if from_database:
            return self._get_data_from_database(symbol, start_date, end_date, interval)
        else:
            raw_data = self.data_provider.get_historical_data(
                symbol, start_date, end_date, interval
            )
            clean_data, _ = self.validator.validate_dataframe(raw_data)
            return clean_data

    def _get_data_from_database(
        self,
        symbol: str,
        start_date: datetime,
        end_date: datetime,
        interval: str
    ) -> pd.DataFrame:
        """
        Retrieve market data from database.

        Args:
            symbol: Trading symbol
            start_date: Start date
            end_date: End date
            interval: Data interval

        Returns:
            pd.DataFrame: Market data from database
        """
        with db_manager.get_session() as session:
            query = session.query(MarketData).filter(
                MarketData.symbol == symbol,
                MarketData.timeframe == interval,
                MarketData.timestamp >= start_date,
                MarketData.timestamp <= end_date
            ).order_by(MarketData.timestamp)

            records = query.all()

            if not records:
                return pd.DataFrame()

            # Convert to DataFrame
            data = []
            for record in records:
                data.append({
                    'timestamp': record.timestamp,
                    'open': float(record.open),
                    'high': float(record.high),
                    'low': float(record.low),
                    'close': float(record.close),
                    'volume': record.volume,
                    'symbol': record.symbol,
                    'timeframe': record.timeframe
                })

            return pd.DataFrame(data)

    def get_current_price(self, symbol: str) -> Optional[float]:
        """
        Get current market price for a symbol.

        Args:
            symbol: Trading symbol

        Returns:
            Optional[float]: Current price or None if unavailable
        """
        return self.data_provider.get_current_price(symbol)

    def get_current_quote(self, symbol: str) -> Optional[dict]:
        """
        Get current market quote for a symbol.

        Returns:
            Optional[dict]: Quote data or None
        """
        return self.data_provider.get_current_quote(symbol)

    def is_market_open(self) -> bool:
        """Check if market is currently open."""
        return self.data_provider.is_market_open()

    def validate_symbol(self, symbol: str) -> bool:
        """Validate if symbol is tradeable."""
        return self.data_provider.validate_symbol(symbol)

    def get_data_quality_report(self, symbol: str, days_back: int = 30) -> dict:
        """
        Generate data quality report for a symbol.

        Args:
            symbol: Trading symbol
            days_back: Number of days to analyze

        Returns:
            dict: Data quality report
        """
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days_back)

        # Get recent data
        df = self.get_historical_data(symbol, start_date, end_date)

        if df.empty:
            return {
                'symbol': symbol,
                'data_quality': 'NO_DATA',
                'recommendations': ['Fetch historical data for this symbol'],
                'warnings': ['No data available']
            }

        # Validate the data
        return self.validator.validate_symbol_data(df, symbol)

    def setup_popular_stocks(self, days_back: int = 7) -> dict:
        """
        Setup data for popular NSE stocks for testing.

        Args:
            days_back: Number of days of historical data to fetch

        Returns:
            dict: Setup results for each symbol
        """
        if not isinstance(self.data_provider, YahooDataProvider):
            return {'error': 'Popular stocks setup only supported for Yahoo Finance'}

        popular_stocks = self.data_provider.get_popular_nse_stocks()
        end_date = datetime.now()
        start_date = end_date - timedelta(days=days_back)

        results = {}

        print(f"📊 Setting up data for {len(popular_stocks)} popular NSE stocks...")

        for symbol in popular_stocks:
            try:
                print(f"  Fetching {symbol}...")
                result = self.fetch_and_store_historical_data(
                    symbol, start_date, end_date, interval="5m", validate=True
                )
                results[symbol] = result

                if result['success']:
                    print(f"    ✅ {result['rows_stored']} rows stored")
                else:
                    print(f"    ❌ Failed: {', '.join(result['errors'])}")

            except Exception as e:
                results[symbol] = {
                    'success': False,
                    'errors': [str(e)]
                }
                print(f"    ❌ Error: {e}")

        # Summary
        successful = sum(1 for r in results.values() if r['success'])
        total_rows = sum(r.get('rows_stored', 0) for r in results.values())

        print(f"\n📊 Setup Summary:")
        print(f"   Successful: {successful}/{len(popular_stocks)} symbols")
        print(f"   Total rows stored: {total_rows}")

        return results

    def get_database_stats(self) -> dict:
        """
        Get statistics about stored market data.

        Returns:
            dict: Database statistics
        """
        with db_manager.get_session() as session:
            # Count total records
            total_records = session.query(MarketData).count()

            # Count unique symbols
            unique_symbols = session.query(MarketData.symbol).distinct().count()

            # Get date range
            if total_records > 0:
                oldest_record = session.query(MarketData.timestamp).order_by(
                    MarketData.timestamp
                ).first()[0]
                newest_record = session.query(MarketData.timestamp).order_by(
                    MarketData.timestamp.desc()
                ).first()[0]
            else:
                oldest_record = newest_record = None

            # Count by timeframe
            timeframe_counts = {}
            timeframes = session.query(MarketData.timeframe).distinct().all()
            for (timeframe,) in timeframes:
                count = session.query(MarketData).filter(
                    MarketData.timeframe == timeframe
                ).count()
                timeframe_counts[timeframe] = count

        return {
            'total_records': total_records,
            'unique_symbols': unique_symbols,
            'oldest_data': oldest_record.isoformat() if oldest_record else None,
            'newest_data': newest_record.isoformat() if newest_record else None,
            'timeframe_counts': timeframe_counts,
            'provider': self.data_provider.provider_name
        }