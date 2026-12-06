CREATE TABLE users (
    user_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    first_name VARCHAR(50) NOT NULL,
    last_name VARCHAR(50) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash TEXT NOT NULL
);


CREATE TABLE textbooks (
    textbook_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    author VARCHAR(150) NOT NULL,
    isbn VARCHAR(20) UNIQUE,
    edition VARCHAR(50),
    subject VARCHAR(100)
);

CREATE TABLE listings (
    listing_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(user_id),
    textbook_id INTEGER NOT NULL REFERENCES textbooks(textbook_id),
    price DECIMAL(10,2) NOT NULL CHECK (price >= 0),
    condition VARCHAR(50) NOT NULL,
    description TEXT,
    status VARCHAR(30) NOT NULL,
    date_listed TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE orders (
    order_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    buyer_id INTEGER NOT NULL REFERENCES users(user_id),
    listing_id INTEGER NOT NULL UNIQUE REFERENCES listings(listing_id),
    purchase_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    total_price DECIMAL(10,2) NOT NULL CHECK (total_price >= 0),
    status VARCHAR(30) NOT NULL
);

CREATE TABLE messages (
    message_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    sender_id INTEGER NOT NULL REFERENCES users(user_id),
    receiver_id INTEGER NOT NULL REFERENCES users(user_id),
    listing_id INTEGER NOT NULL REFERENCES listings(listing_id),
    message_text TEXT NOT NULL,
    time_sent TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CHECK (sender_id <> receiver_id)
);

CREATE TABLE reviews (
    review_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    reviewer_id INTEGER NOT NULL REFERENCES users(user_id),
    reviewed_user_id INTEGER NOT NULL REFERENCES users(user_id),
    order_id INTEGER NOT NULL UNIQUE REFERENCES orders(order_id),
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    review_text TEXT,
    review_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
