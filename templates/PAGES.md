# Page / URL / context agreement (Bobby + Jerome)

Based on schema.sql. "Context" = variables the view passes to the template.

| Page | URL name | Template | Context | Tables |
|---|---|---|---|---|
| Browse + search listings | `listing_list` | `listings/list.html` | `listings` | listings, textbooks, users |
| Listing detail | `listing_detail` (pk) | `listings/detail.html` | `listing`, `seller_reviews` | listings, textbooks, users, reviews |
| Create listing | `listing_create` | `listings/form.html` | `form` | listings |
| Edit listing | `listing_update` (pk) | `listings/form.html` | `form`, `listing` | listings |
| Delete listing | `listing_delete` (pk) | `listings/confirm_delete.html` | `listing` | listings |
| Add textbook | `textbook_create` | `textbooks/form.html` | `form` | textbooks |
| Register | `register` | `accounts/register.html` | `form` | users |
| Log in / out | `login` / `logout` | `accounts/login.html` | `form` | users |
| User profile | `profile` (pk) | `accounts/profile.html` | `profile_user`, `listings`, `reviews`, `average_rating` | users, listings, reviews |
| Buy (confirm) | `order_create` (listing pk) | `orders/confirm.html` | `listing` | orders, listings |
| My orders | `order_list` | `orders/list.html` | `bought_orders`, `sold_orders` | orders |
| Order detail | `order_detail` (pk) | `orders/detail.html` | `order` | orders |
| Write review | `review_create` (order pk) | `reviews/form.html` | `form`, `order` | reviews |
| Inbox | `inbox` | `messages/inbox.html` | `conversations` | messages |
| Message thread | `message_thread` (listing pk, user pk) | `messages/thread.html` | `chat_messages`, `listing`, `other_user`, `form` | messages |
| Dashboard (Veronica) | `dashboard` | `dashboard.html` | TBD | multi-table |

Note: avoid the context name `messages` for chat messages. Django already uses it for flash alerts (used in base.html).

## Values to agree on (schema leaves these as free text)
- `listings.condition`: New, Like new, Good, Fair, Poor
- `listings.status`: Available, Pending, Sold
- `orders.status`: Pending, Completed, Cancelled
