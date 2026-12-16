import csv
import cv2


def process_batch(input_dir, output_dir, params):
    with (output_dir/'report.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['file', 'mean_gray', 'dark'])
        for path in sorted(input_dir.glob('*.jpg')):
            gray = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            avg = float(gray.mean())
            writer.writerow([path.name, round(avg, 2), int(avg < params['threshold'])])
