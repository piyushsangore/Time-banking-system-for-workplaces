import argparse
import logging
from datetime import datetime, timezone
from time import sleep

from pymongo.errors import PyMongoError


def main():
    parser = argparse.ArgumentParser(description='Refund overdue live Time Bank tasks.')
    parser.add_argument('--interval', type=int, default=60, help='Seconds between batches (default: 60).')
    parser.add_argument('--once', action='store_true', help='Process one batch and exit.')
    args = parser.parse_args()
    if args.interval <= 0:
        parser.error('--interval must be positive')

    from models.task_model import TaskModel

    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')
    if not args.once:
        logging.info('Expiry worker started. Interval: %d seconds. Press Ctrl+C to stop.', args.interval)

    after_id = None
    try:
        while True:
            try:
                after_id, failed = TaskModel.expire_old_tasks(datetime.now(timezone.utc), after_id=after_id)
            except PyMongoError as error:
                logging.warning('Could not read the expiry batch (%s).', type(error).__name__)
                failed = 1
            else:
                if failed:
                    logging.warning('%d task refund(s) could not be confirmed and will be checked again.', failed)
            if args.once:
                return int(bool(failed))
            sleep(args.interval)
    except KeyboardInterrupt:
        logging.info('Expiry worker stopped.')
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
