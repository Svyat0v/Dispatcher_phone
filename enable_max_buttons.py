"""Update buttons on a previously sent order without resending it."""
import argparse
from app.services.order_service import restore_max_order_buttons

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("order_id", type=int)
    args = parser.parse_args()
    success, message = restore_max_order_buttons(args.order_id)
    print(message)
    raise SystemExit(0 if success else 1)
