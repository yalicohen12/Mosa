-- Watchlist "new filing" badge: remember the latest filing date (ISO date) the user has seen for each watched ticker.
-- Set when the ticker is added and when the user marks the row as seen; a newer latest filing shows the badge.
ALTER TABLE watchlist_items ADD COLUMN seen_filing TEXT;
