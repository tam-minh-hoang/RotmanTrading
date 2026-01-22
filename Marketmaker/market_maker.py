#!/usr/bin/env python3
"""
Algorithmic Market Making Bot - ALGO2
Advanced multi-level market making with inventory management and adaptive strategies
"""

import time
import sys
from collections import deque
from datetime import datetime
import statistics

# Add the path to your api_wrapper
sys.path.append('/mnt/user-data/uploads')
from api_wrapper import API


class MarketMakerConfig:
    """Configuration parameters for the market making strategy"""
    
    # Core parameters
    TICKER = "ALGO"
    POLL_INTERVAL = 0.15  # 150ms polling rate
    
    # Position limits (stay under the hard limit)
    HARD_POSITION_LIMIT = 25000
    SOFT_POSITION_LIMIT = 20000  # Start unwinding here
    
    # Time phases (in seconds)
    PHASE_1_END = 90   # Aggressive phase
    PHASE_2_END = 210  # Balanced phase
    PHASE_3_END = 300  # Unwind phase
    
    # Order scaling configuration
    NUM_LEVELS = 4  # Number of price levels per side
    
    # Phase 1: Aggressive (0-90s)
    PHASE_1_BASE_SPREAD = 0.03
    PHASE_1_LEVEL_SPACING = 0.02
    PHASE_1_BASE_SIZE = 4000
    PHASE_1_SIZE_DECAY = 0.8  # Each level is 80% of previous
    
    # Phase 2: Balanced (90-210s)
    PHASE_2_BASE_SPREAD = 0.05
    PHASE_2_LEVEL_SPACING = 0.03
    PHASE_2_BASE_SIZE = 3000
    PHASE_2_SIZE_DECAY = 0.75
    
    # Phase 3: Unwind (210-300s)
    PHASE_3_BASE_SPREAD = 0.07
    PHASE_3_LEVEL_SPACING = 0.04
    PHASE_3_BASE_SIZE = 2000
    PHASE_3_SIZE_DECAY = 0.7
    
    # Inventory management
    INVENTORY_SKEW_FACTOR = 0.0001  # Price adjustment per share of inventory
    INVENTORY_SIZE_REDUCTION = 0.5  # Reduce size when inventory is skewed
    
    # Volatility parameters
    VOLATILITY_WINDOW = 20  # Look back 20 ticks for volatility
    VOLATILITY_MULTIPLIER = 2.0  # Spread multiplier in high volatility
    HIGH_VOLATILITY_THRESHOLD = 0.015  # 1.5% price range
    
    # Order book imbalance
    IMBALANCE_THRESHOLD = 0.3  # Significant imbalance level
    IMBALANCE_SPREAD_ADJUSTMENT = 0.02  # Spread adjustment for imbalance


class MarketMaker:
    """Main market making algorithm"""
    
    def __init__(self, config=None):
        self.config = config or MarketMakerConfig()
        self.api = API
        
        # State tracking
        self.position = 0
        self.start_time = None
        self.tick_count = 0
        
        # Price history for volatility calculation
        self.price_history = deque(maxlen=self.config.VOLATILITY_WINDOW)
        
        # Order tracking
        self.active_orders = {}
        
        # Performance tracking
        self.total_fills = 0
        self.total_volume = 0
        self.realized_pnl = 0
        
        print("=" * 60)
        print("MARKET MAKER INITIALIZED")
        print("=" * 60)
        print(f"Ticker: {self.config.TICKER}")
        print(f"Poll Interval: {self.config.POLL_INTERVAL}s")
        print(f"Levels: {self.config.NUM_LEVELS}")
        print("=" * 60)
    
    def get_elapsed_time(self):
        """Get elapsed time since start"""
        if self.start_time is None:
            return 0
        return time.time() - self.start_time
    
    def get_current_phase(self):
        """Determine current trading phase"""
        elapsed = self.get_elapsed_time()
        if elapsed < self.config.PHASE_1_END:
            return 1
        elif elapsed < self.config.PHASE_2_END:
            return 2
        else:
            return 3
    
    def get_phase_params(self):
        """Get parameters for current phase"""
        phase = self.get_current_phase()
        
        if phase == 1:
            return {
                'base_spread': self.config.PHASE_1_BASE_SPREAD,
                'level_spacing': self.config.PHASE_1_LEVEL_SPACING,
                'base_size': self.config.PHASE_1_BASE_SIZE,
                'size_decay': self.config.PHASE_1_SIZE_DECAY,
            }
        elif phase == 2:
            return {
                'base_spread': self.config.PHASE_2_BASE_SPREAD,
                'level_spacing': self.config.PHASE_2_LEVEL_SPACING,
                'base_size': self.config.PHASE_2_BASE_SIZE,
                'size_decay': self.config.PHASE_2_SIZE_DECAY,
            }
        else:  # Phase 3
            return {
                'base_spread': self.config.PHASE_3_BASE_SPREAD,
                'level_spacing': self.config.PHASE_3_LEVEL_SPACING,
                'base_size': self.config.PHASE_3_BASE_SIZE,
                'size_decay': self.config.PHASE_3_SIZE_DECAY,
            }
    
    def get_market_data(self):
        """Fetch current market data"""
        try:
            book = self.api.sec_book(self.config.TICKER)
            
            # Extract best bid/ask
            best_bid = None
            best_ask = None
            bid_volume = 0
            ask_volume = 0
            
            if book.get('bids'):
                best_bid = book['bids'][0]['price']
                # Sum top 5 levels for imbalance
                bid_volume = sum(b.get('quantity', 0) for b in book['bids'][:5])
            
            if book.get('asks'):
                best_ask = book['asks'][0]['price']
                # Sum top 5 levels for imbalance
                ask_volume = sum(a.get('quantity', 0) for a in book['asks'][:5])
            
            # Calculate mid price
            if best_bid and best_ask:
                mid = (best_bid + best_ask) / 2
            elif best_bid:
                mid = best_bid + 0.05
            elif best_ask:
                mid = best_ask - 0.05
            else:
                # Fallback to last trade
                mid = 10.00  # Default starting price
            
            # Calculate order book imbalance
            total_volume = bid_volume + ask_volume
            if total_volume > 0:
                imbalance = (bid_volume - ask_volume) / total_volume
            else:
                imbalance = 0
            
            return {
                'mid': mid,
                'best_bid': best_bid,
                'best_ask': best_ask,
                'imbalance': imbalance,
                'bid_volume': bid_volume,
                'ask_volume': ask_volume,
            }
        
        except Exception as e:
            print(f"[ERROR] Failed to get market data: {e}")
            return None
    
    def calculate_volatility(self):
        """Calculate recent price volatility"""
        if len(self.price_history) < 5:
            return 0
        
        try:
            price_range = max(self.price_history) - min(self.price_history)
            avg_price = statistics.mean(self.price_history)
            
            if avg_price > 0:
                return price_range / avg_price
            return 0
        except:
            return 0
    
    def calculate_spread_adjustments(self, market_data):
        """Calculate dynamic spread adjustments based on volatility and imbalance"""
        adjustments = {
            'volatility_mult': 1.0,
            'imbalance_adjustment': 0,
        }
        
        # Volatility adjustment
        volatility = self.calculate_volatility()
        if volatility > self.config.HIGH_VOLATILITY_THRESHOLD:
            adjustments['volatility_mult'] = self.config.VOLATILITY_MULTIPLIER
        elif volatility > self.config.HIGH_VOLATILITY_THRESHOLD / 2:
            adjustments['volatility_mult'] = 1.5
        
        # Order book imbalance adjustment
        imbalance = market_data['imbalance']
        if abs(imbalance) > self.config.IMBALANCE_THRESHOLD:
            # Positive imbalance (more bids) = price going up
            # Widen ask, tighten bid
            if imbalance > 0:
                adjustments['imbalance_adjustment'] = self.config.IMBALANCE_SPREAD_ADJUSTMENT
            else:
                adjustments['imbalance_adjustment'] = -self.config.IMBALANCE_SPREAD_ADJUSTMENT
        
        return adjustments
    
    def calculate_inventory_skew(self):
        """Calculate price skew based on current inventory"""
        # Positive position (long) = push prices down to encourage selling
        # Negative position (short) = push prices up to encourage buying
        skew = -self.position * self.config.INVENTORY_SKEW_FACTOR
        
        return skew
    
    def calculate_size_adjustment(self):
        """Adjust order sizes based on inventory"""
        abs_position = abs(self.position)
        
        # Start reducing sizes as we approach soft limit
        if abs_position > self.config.SOFT_POSITION_LIMIT * 0.5:
            reduction_factor = 1 - ((abs_position - self.config.SOFT_POSITION_LIMIT * 0.5) / 
                                   (self.config.SOFT_POSITION_LIMIT * 0.5))
            return max(0.3, reduction_factor)  # Don't go below 30% of base size
        
        return 1.0
    
    def generate_order_levels(self, market_data):
        """Generate multi-level order ladder"""
        phase_params = self.get_phase_params()
        adjustments = self.calculate_spread_adjustments(market_data)
        inventory_skew = self.calculate_inventory_skew()
        size_adjustment = self.calculate_size_adjustment()
        
        mid = market_data['mid']
        base_spread = phase_params['base_spread'] * adjustments['volatility_mult']
        level_spacing = phase_params['level_spacing']
        base_size = phase_params['base_size'] * size_adjustment
        size_decay = phase_params['size_decay']
        
        # Track inventory imbalance
        inventory_ratio = self.position / self.config.SOFT_POSITION_LIMIT
        
        bid_orders = []
        ask_orders = []
        
        # Phase 3: Aggressive unwinding
        if self.get_current_phase() == 3 and abs(self.position) > 5000:
            # One-sided quoting if heavily skewed
            if self.position > 5000:  # Long position - only quote asks
                for i in range(self.config.NUM_LEVELS):
                    price = mid + base_spread + (i * level_spacing) + inventory_skew
                    price = round(price, 2)
                    size = int(base_size * (size_decay ** i))
                    size = max(100, min(5000, size))  # Clamp to valid range
                    ask_orders.append({'price': price, 'size': size})
                return {'bids': [], 'asks': ask_orders}
            
            elif self.position < -5000:  # Short position - only quote bids
                for i in range(self.config.NUM_LEVELS):
                    price = mid - base_spread - (i * level_spacing) + inventory_skew
                    price = round(price, 2)
                    size = int(base_size * (size_decay ** i))
                    size = max(100, min(5000, size))
                    bid_orders.append({'price': price, 'size': size})
                return {'bids': bid_orders, 'asks': []}
        
        # Normal two-sided market making
        for i in range(self.config.NUM_LEVELS):
            # Calculate bid price and size
            bid_price = mid - base_spread - (i * level_spacing) + inventory_skew
            bid_price += adjustments['imbalance_adjustment']  # Imbalance adjustment
            bid_price = round(bid_price, 2)
            
            # Reduce bid sizes if we're long
            bid_size = base_size * (size_decay ** i)
            if inventory_ratio > 0.3:  # We're long, reduce bid sizes
                bid_size *= (1 - inventory_ratio * 0.7)
            bid_size = int(bid_size)
            bid_size = max(100, min(5000, bid_size))
            
            bid_orders.append({'price': bid_price, 'size': bid_size})
            
            # Calculate ask price and size
            ask_price = mid + base_spread + (i * level_spacing) + inventory_skew
            ask_price += adjustments['imbalance_adjustment']
            ask_price = round(ask_price, 2)
            
            # Reduce ask sizes if we're short
            ask_size = base_size * (size_decay ** i)
            if inventory_ratio < -0.3:  # We're short, reduce ask sizes
                ask_size *= (1 - abs(inventory_ratio) * 0.7)
            ask_size = int(ask_size)
            ask_size = max(100, min(5000, ask_size))
            
            ask_orders.append({'price': ask_price, 'size': ask_size})
        
        return {'bids': bid_orders, 'asks': ask_orders}
    
    def cancel_all_orders(self):
        """Cancel all active orders"""
        try:
            orders = self.api.orders(self.config.TICKER)
            if orders:
                for order in orders:
                    self.api.cancel_order(order['order_id'])
                print(f"[CANCEL] Cancelled {len(orders)} orders")
        except Exception as e:
            print(f"[ERROR] Failed to cancel orders: {e}")
    
    def place_orders(self, order_levels):
        """Place orders at calculated levels"""
        orders_placed = 0
        
        # Place bid orders
        for bid in order_levels['bids']:
            try:
                # Check position limit before placing
                if self.position + bid['size'] > self.config.HARD_POSITION_LIMIT:
                    continue
                
                if self.api.place_order(self.config.TICKER, "BUY", bid['size'], bid['price']):
                    orders_placed += 1
            except Exception as e:
                print(f"[ERROR] Failed to place bid: {e}")
        
        # Place ask orders
        for ask in order_levels['asks']:
            try:
                # Check position limit before placing
                if self.position - ask['size'] < -self.config.HARD_POSITION_LIMIT:
                    continue
                
                if self.api.place_order(self.config.TICKER, "SELL", ask['size'], ask['price']):
                    orders_placed += 1
            except Exception as e:
                print(f"[ERROR] Failed to place ask: {e}")
        
        return orders_placed
    
    def update_position(self):
        """Update current position"""
        try:
            self.position = self.api.position(self.config.TICKER)
        except Exception as e:
            print(f"[ERROR] Failed to update position: {e}")
    
    def print_status(self):
        """Print current status"""
        elapsed = self.get_elapsed_time()
        phase = self.get_current_phase()
        
        print(f"\n[{elapsed:.1f}s] Phase {phase} | Tick {self.tick_count}")
        print(f"Position: {self.position:+,.0f} | Fills: {self.total_fills} | Volume: {self.total_volume:,.0f}")
        
        if len(self.price_history) > 0:
            vol = self.calculate_volatility()
            print(f"Mid: ${self.price_history[-1]:.2f} | Volatility: {vol*100:.2f}%")
    
    def run(self):
        """Main trading loop"""
        print("\n[START] Market maker starting...\n")
        self.start_time = time.time()
        
        try:
            while True:
                self.tick_count += 1
                elapsed = self.get_elapsed_time()
                
                # Stop at 300 seconds
                if elapsed >= self.config.PHASE_3_END:
                    print("\n[STOP] Time limit reached")
                    break
                
                # Update position
                self.update_position()
                
                # Get market data
                market_data = self.get_market_data()
                if market_data is None:
                    time.sleep(self.config.POLL_INTERVAL)
                    continue
                
                # Update price history for volatility calculation
                self.price_history.append(market_data['mid'])
                
                # Cancel all existing orders (reset strategy)
                self.cancel_all_orders()
                
                # Generate new order levels
                order_levels = self.generate_order_levels(market_data)
                
                # Place orders
                orders_placed = self.place_orders(order_levels)
                
                # Print status every 10 ticks (~1.5 seconds)
                if self.tick_count % 10 == 0:
                    self.print_status()
                
                # Sleep until next poll
                time.sleep(self.config.POLL_INTERVAL)
        
        except KeyboardInterrupt:
            print("\n[STOP] Interrupted by user")
        
        except Exception as e:
            print(f"\n[ERROR] Fatal error: {e}")
            import traceback
            traceback.print_exc()
        
        finally:
            # Clean up
            print("\n[CLEANUP] Cancelling all orders...")
            self.cancel_all_orders()
            self.update_position()
            
            print("\n" + "=" * 60)
            print("FINAL SUMMARY")
            print("=" * 60)
            print(f"Runtime: {self.get_elapsed_time():.1f}s")
            print(f"Total Ticks: {self.tick_count}")
            print(f"Final Position: {self.position:+,.0f} shares")
            print(f"Total Fills: {self.total_fills}")
            print(f"Total Volume: {self.total_volume:,.0f} shares")
            print("=" * 60)


def main():
    """Entry point"""
    # Create custom config if needed
    config = MarketMakerConfig()
    
    # You can override parameters here:
    # config.NUM_LEVELS = 5
    # config.PHASE_1_BASE_SPREAD = 0.04
    # etc.
    
    # Create and run market maker
    mm = MarketMaker(config)
    mm.run()


if __name__ == "__main__":
    main()
