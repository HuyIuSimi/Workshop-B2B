"""Transparent planning estimate, not a billing cap or Pricing Calculator export."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RATES = {'api_per_million': 1, 'lambda_request_per_million': .2,
         # Conservative x86 rate used as ceiling for the selected arm64 runtime.
         'lambda_gb_second_budget_rate': .0000166667,
         'ddb_write_per_million': .625, 'ddb_read_per_million': .125,
         'ddb_storage_gb_month': .25, 'ddb_pitr_gb_month': .20,
         'amplify_gb_month': .023, 'amplify_egress_gb': .15,
         'amplify_build_minute': .01, 'cognito_lite_mau': .0055,
         'logs_ingest_gb': .50, 'logs_archive_gb_month': .03, 'alarm_month': .10,
         'dashboard_month': 3.00, 'xray_traces_per_million': 5.00, 'sns_email_per_100k': 2.00,
         'budget_without_actions': 0,
         's3_storage_gb_month': .023, 's3_put_per_1000': .005,
         'websocket_messages_per_million': 1.00, 'websocket_connection_minutes_per_million': .25}


def estimate(days, requests, writes, reads, egress, logs, ws_minutes, ws_messages, ws_invocations):
    fraction = days / 30
    return {
        'HTTP API': requests / 1e6 * RATES['api_per_million'],
        'Lambda requests + compute (256 MB, assumed 500 ms average)': requests / 1e6 * .2 + requests * .25 * .5 * RATES['lambda_gb_second_budget_rate'],
        'DynamoDB WRU incl. transaction/index allowance': writes / 1e6 * .625,
        'DynamoDB RRU': reads / 1e6 * .125,
        'DynamoDB table + indexes (0.03 GB)': .03 * .25 * fraction,
        'PITR (conservative 1 GB budget allocation)': 1 * .20 * fraction,
        'Amplify storage (0.01 GB)': .01 * .023 * fraction,
        'Amplify data out': egress * .15,
        'Build allowance (10 minutes; local build normally avoids hosted builds)': 10 * .01,
        'Cognito Lite (3 MAU, before eligible free allowance)': 3 * .0055,
        'CloudWatch logs ingestion': logs * .50,
        'CloudWatch log storage (conservative whole retained volume)': logs * .03 * fraction,
        'CloudWatch 4 standard alarms (API 5xx, Lambda errors, Lambda throttles, DynamoDB throttles)': 4 * .10 * fraction,
        'CloudWatch dashboard (3 dashboards are in the CloudWatch free tier; charged here without it)': 3.00 * fraction,
        'API access logs ingestion (~400 bytes per request)': requests * 400 / 1e9 * .50,
        'X-Ray traces (first 100,000 per month are free tier; charged here without it)': requests / 1e6 * 5.00,
        'SNS email notifications (assume 20 alarm emails)': 20 / 100000 * 2.00,
        'AWS Budgets cost budget without actions (free)': 0,
        'S3 artifacts 0.01 GB + 20 PUTs': .01 * .023 * fraction + 20 / 1000 * .005,
        'Realtime: WebSocket connection minutes (3 users x 8 h/day open tab)': ws_minutes / 1e6 * .25,
        'Realtime: WebSocket messages (push frames + connects, rounded up)': ws_messages / 1e6 * 1.00,
        'Realtime: ws/notify Lambda requests + compute (256 MB, assumed 200 ms)': ws_invocations / 1e6 * .2 + ws_invocations * .25 * .2 * RATES['lambda_gb_second_budget_rate'],
        'Realtime: DynamoDB connection writes/deletes + fan-out queries': ws_invocations / 1e6 * (.625 + .125),
        'Realtime: DynamoDB Streams reads by Lambda trigger (no charge)': 0,
        'Realtime: 3 standard alarms (ws errors, notify errors, IteratorAge)': 3 * .10 * fraction,
        'Other transfer/operations budget allowance, not a tariff quote': .10,
    }


if __name__ == '__main__':
    scenarios = {'one_day': estimate(1, 1000, 3000, 5000, .1, .005, 1440, 1000, 600),
                 'thirty_days': estimate(30, 10000, 15000, 30000, .5, .05, 43200, 15000, 17000)}
    result = {'region': 'ap-southeast-2', 'rate_reference': 'Published us-east-1 rates; Sydney rates are typically somewhat higher - confirm in AWS Pricing Calculator.',
              'pricing_review_date': '2026-11-30',
              'assumptions': 'No discounts applied; includes budget allowances. Not actual metered usage.',
              'rates': RATES, 'scenarios': {name: {'items_usd': values, 'total_usd': sum(values.values())}
                                           for name, values in scenarios.items()}}
    path = ROOT / 'docs' / 'cost-estimate.json'
    path.write_text(json.dumps(result, indent=2), encoding='utf-8')
    for name, values in scenarios.items():
        print(name, f"USD {sum(values.values()):.4f}")
