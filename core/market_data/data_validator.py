"""
Data validation utilities for market data quality checks.

Ensures data integrity before storage and usage in trading algorithms.
Invalid data can lead to incorrect trading decisions and losses.
"""

from datetime import datetime
from typing import List, Tuple

import pandas as pd


class DataValidator:
    """
    Comprehensive market data validation.

    Validates OHLCV data for:
    - Price integrity (High >= Low, etc.)
    - Volume validity
    - Timestamp consistency
    - Missing data detection
    """

    @staticmethod
    def validate_ohlcv_row(row: pd.Series) -> Tuple[bool, List[str]]:
        """
        Validate a single OHLCV data row.

        Args:
            row: pandas Series with OHLC and Volume data

        Returns:
            Tuple[bool, List[str]]: (is_valid, list_of_errors)
        """
        errors = []

        # Check for required columns
        required_cols = ['open', 'high', 'low', 'close', 'volume']
        missing_cols = [col for col in required_cols if col not in row.index]
        if missing_cols:
            errors.append(f"Missing required columns: {missing_cols}")
            return False, errors

        # Extract values
        open_price = row['open']
        high_price = row['high']
        low_price = row['low']
        close_price = row['close']
        volume = row['volume']

        # Check for null or NaN values
        if pd.isna([open_price, high_price, low_price, close_price, volume]).any():
            errors.append("Contains null or NaN values")

        # Check for positive prices
        if any(price <= 0 for price in [open_price, high_price, low_price, close_price]):
            errors.append("Price values must be positive")

        # Check for negative volume
        if volume < 0:
            errors.append("Volume cannot be negative")

        # Check OHLC relationships
        if high_price < max(open_price, close_price):
            errors.append(f"High ({high_price}) cannot be lower than max of Open/Close")

        if low_price > min(open_price, close_price):
            errors.append(f"Low ({low_price}) cannot be higher than min of Open/Close")

        if high_price < low_price:
            errors.append(f"High ({high_price}) cannot be lower than Low ({low_price})")

        # Check for extreme price movements (circuit breaker simulation)
        price_change_pct = abs(close_price - open_price) / open_price * 100
        if price_change_pct > 20:  # 20% movement in single candle is suspicious
            errors.append(f"Extreme price movement: {price_change_pct:.2f}%")

        return len(errors) == 0, errors

    @staticmethod
    def validate_dataframe(df: pd.DataFrame) -> Tuple[pd.DataFrame, dict]:
        """
        Validate entire DataFrame of OHLCV data.

        Args:
            df: DataFrame with OHLCV data

        Returns:
            Tuple[pd.DataFrame, dict]: (cleaned_dataframe, validation_report)
        """
        if df.empty:
            return df, {
                'total_rows': 0,
                'valid_rows': 0,
                'invalid_rows': 0,
                'errors': ['DataFrame is empty'],
                'validation_passed': False
            }

        validation_report = {
            'total_rows': len(df),
            'valid_rows': 0,
            'invalid_rows': 0,
            'errors': [],
            'row_errors': {},
            'validation_passed': False
        }

        valid_indices = []

        for idx, row in df.iterrows():
            is_valid, row_errors = DataValidator.validate_ohlcv_row(row)

            if is_valid:
                valid_indices.append(idx)
                validation_report['valid_rows'] += 1
            else:
                validation_report['invalid_rows'] += 1
                validation_report['row_errors'][idx] = row_errors
                validation_report['errors'].extend(row_errors)

        # Create cleaned DataFrame with only valid rows
        cleaned_df = df.loc[valid_indices].copy() if valid_indices else pd.DataFrame()

        # Check for timestamp gaps
        if not cleaned_df.empty and 'timestamp' in cleaned_df.columns:
            timestamp_gaps = DataValidator._check_timestamp_gaps(cleaned_df)
            if timestamp_gaps:
                validation_report['errors'].extend(timestamp_gaps)

        validation_report['validation_passed'] = (
            validation_report['valid_rows'] > 0 and
            validation_report['invalid_rows'] == 0
        )

        return cleaned_df, validation_report

    @staticmethod
    def _check_timestamp_gaps(df: pd.DataFrame) -> List[str]:
        """
        Check for unusual gaps in timestamp data.

        Args:
            df: DataFrame with 'timestamp' column

        Returns:
            List[str]: List of gap warnings
        """
        errors = []

        if len(df) < 2:
            return errors

        # Sort by timestamp
        df_sorted = df.sort_values('timestamp')
        timestamps = pd.to_datetime(df_sorted['timestamp'])

        # Calculate time differences
        time_diffs = timestamps.diff().dropna()

        if time_diffs.empty:
            return errors

        # Detect large gaps (more than 1 hour for 5-minute data)
        large_gaps = time_diffs[time_diffs > pd.Timedelta(hours=1)]

        if not large_gaps.empty:
            errors.append(f"Found {len(large_gaps)} large time gaps (>1 hour)")

        # Check for duplicate timestamps
        duplicate_timestamps = timestamps[timestamps.duplicated()]
        if not duplicate_timestamps.empty:
            errors.append(f"Found {len(duplicate_timestamps)} duplicate timestamps")

        return errors

    @staticmethod
    def validate_symbol_data(df: pd.DataFrame, symbol: str) -> dict:
        """
        Validate data specific to a trading symbol.

        Args:
            df: DataFrame with market data
            symbol: Trading symbol

        Returns:
            dict: Symbol-specific validation report
        """
        report = {
            'symbol': symbol,
            'data_quality': 'GOOD',
            'recommendations': [],
            'warnings': []
        }

        if df.empty:
            report['data_quality'] = 'NO_DATA'
            report['warnings'].append('No data available for symbol')
            return report

        # Check data recency
        if 'timestamp' in df.columns:
            latest_timestamp = pd.to_datetime(df['timestamp']).max()
            days_old = (datetime.now() - latest_timestamp.to_pydatetime()).days

            if days_old > 7:
                report['warnings'].append(f'Data is {days_old} days old')
                if days_old > 30:
                    report['data_quality'] = 'STALE'

        # Check volume consistency
        if 'volume' in df.columns:
            zero_volume_pct = (df['volume'] == 0).sum() / len(df) * 100

            if zero_volume_pct > 10:
                report['warnings'].append(f'{zero_volume_pct:.1f}% of candles have zero volume')
                report['data_quality'] = 'POOR'

            # Check for suspiciously low average volume
            avg_volume = df['volume'].mean()
            if avg_volume < 1000:  # Very low volume
                report['warnings'].append('Very low average volume detected')
                report['recommendations'].append('Consider using more liquid stocks')

        # Check price stability
        if all(col in df.columns for col in ['open', 'close']):
            # Convert Decimal to float for statistical calculations
            close_prices = df['close'].astype(float)
            price_volatility = (close_prices.std() / close_prices.mean()) * 100

            if price_volatility > 50:  # Very high volatility
                report['warnings'].append('High price volatility detected')
                report['recommendations'].append('Use tighter risk controls')

        return report

    @staticmethod
    def print_validation_report(report: dict) -> None:
        """
        Print a formatted validation report.

        Args:
            report: Validation report dictionary
        """
        print("\n" + "="*50)
        print("DATA VALIDATION REPORT")
        print("="*50)

        print(f"Total Rows: {report['total_rows']}")
        print(f"Valid Rows: {report['valid_rows']}")
        print(f"Invalid Rows: {report['invalid_rows']}")

        if report['validation_passed']:
            print("✅ Validation Status: PASSED")
        else:
            print("❌ Validation Status: FAILED")

        if report['errors']:
            print("\n🚨 ERRORS FOUND:")
            for error in set(report['errors']):  # Remove duplicates
                print(f"  • {error}")

        if 'symbol' in report:
            print(f"\n📊 Symbol: {report['symbol']}")
            print(f"Data Quality: {report['data_quality']}")

            if report['warnings']:
                print("\n⚠️  WARNINGS:")
                for warning in report['warnings']:
                    print(f"  • {warning}")

            if report['recommendations']:
                print("\n💡 RECOMMENDATIONS:")
                for rec in report['recommendations']:
                    print(f"  • {rec}")

        print("="*50)