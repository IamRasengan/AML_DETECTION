#!/usr/bin/env python
"""Convert IBM AML dataset to the backend's expected transactions.csv format."""

import argparse
import pandas as pd
from pathlib import Path


def convert(input_path: str, output_path: str, max_rows: int = None):
    print(f"Reading {input_path}...")
    
    chunks = pd.read_csv(input_path, chunksize=100000)
    
    output_rows = []
    total_rows = 0
    
    for chunk in chunks:
        chunk = chunk.rename(columns={
            'Timestamp': 'timestamp',
            'From Bank': 'from_bank',
            'Account': 'from_account',
            'To Bank': 'to_bank',
            'Account.1': 'to_account',
            'Amount Received': 'amount_received',
            'Receiving Currency': 'receiving_currency',
            'Amount Paid': 'amount_paid',
            'Payment Currency': 'payment_currency',
            'Payment Format': 'payment_type',
            'Is Laundering': 'is_laundering'
        })
        
        chunk['txn_id'] = chunk.index.astype(str) + '_' + chunk['from_account'].astype(str)
        
        chunk['timestamp'] = pd.to_datetime(chunk['timestamp'], format='%Y/%m/%d %H:%M').dt.strftime('%Y-%m-%dT%H:%M:%SZ')
        
        chunk['amount'] = chunk['amount_paid'].astype(float)
        chunk['currency'] = chunk['payment_currency']
        
        out_chunk = chunk[['txn_id', 'timestamp', 'from_account', 'to_account', 
                          'amount', 'currency', 'payment_type', 'is_laundering']].copy()
        
        out_chunk['typology'] = ''
        
        output_rows.append(out_chunk)
        total_rows += len(chunk)
        
        if max_rows and total_rows >= max_rows:
            break
    
    df = pd.concat(output_rows, ignore_index=True)
    if max_rows:
        df = df.head(max_rows)
    
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    
    print(f"Writing {len(df)} rows to {output_path}...")
    df.to_csv(output_path, index=False)
    print(f"Done! Dataset stats:")
    print(f"  Rows: {len(df)}")
    print(f"  Laundering: {df['is_laundering'].sum()} ({df['is_laundering'].mean()*100:.2f}%)")
    print(f"  Amount range: ${df['amount'].min():.2f} - ${df['amount'].max():.2f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Convert IBM AML dataset to backend format")
    parser.add_argument("--input", required=True, help="Path to IBM AML transactions CSV")
    parser.add_argument("--output", required=True, help="Output path for transactions.csv")
    parser.add_argument("--rows", type=int, default=None, help="Max rows to convert (for testing)")
    args = parser.parse_args()
    
    convert(args.input, args.output, args.rows)