"""CLI for headless batch operation and regression tests.
Run: python cli.py --input PATH --catalog PATH --output DIRECTORY
Exit codes: 0=success, 2=missing/occupied bunker, 1=other error.
"""
import argparse,sys
from engine import execute,CatalogGapError

def main():
    ap=argparse.ArgumentParser(description='NOCTURNE — комплектовка PDF в Excel')
    ap.add_argument('--input',required=True,help='PDF, ZIP с PDF или папка PDF')
    ap.add_argument('--catalog',required=True,help='Редактируемый справочник .xlsx или исходный .xls')
    ap.add_argument('--output',required=True,help='Существующая папка результатов')
    args=ap.parse_args()
    try:
        result=execute(args.input,args.catalog,args.output,print)
        print(f'ГОТОВО: {result["package_count"]} программ, {result["output_dir"]}')
        return 0
    except CatalogGapError as e:
        print(str(e),file=sys.stderr);return 2
    except Exception as e:
        print('ОШИБКА: '+str(e),file=sys.stderr);return 1
if __name__=='__main__':sys.exit(main())
