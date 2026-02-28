CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    signup_date TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    country_code CHAR(2) NOT NULL,
    subscription_tier VARCHAR(50) DEFAULT 'free',
    lifetime_value NUMERIC(10, 2) DEFAULT 0.00
);

-- 2. Bulk insert 10 million rows (Fastest way)
INSERT INTO users (name, email, country_code, subscription_tier, lifetime_value)
SELECT 
    'User ' || i,
    'user' || i || '@example.com',
    (ARRAY['US', 'GB', 'DE', 'FR', 'IN', 'JP', 'BR', 'CA'])[floor(random() * 8 + 1)],
    (ARRAY['free', 'premium', 'enterprise'])[floor(random() * 3 + 1)],
    (random() * 1000)::numeric(10,2)
FROM generate_series(1, 10000000) s(i);

-- 3. Create indexes at the end to save time
CREATE INDEX idx_users_country_code ON users(country_code);
CREATE INDEX idx_users_subscription_tier ON users(subscription_tier);
CREATE INDEX idx_users_lifetime_value ON users(lifetime_value);