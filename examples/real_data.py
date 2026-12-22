"""Write the Wisconsin diagnostic breast cancer dataset in the import format."""

import csv
import sys

from sklearn.datasets import load_breast_cancer


def export(stream):
    data = load_breast_cancer()
    writer = csv.writer(stream)
    writer.writerow([s.replace(" ", "_") for s in data.feature_names] + ["label"])
    writer.writerows([*row, label] for row, label in zip(data.data, data.target))


if __name__ == "__main__":
    export(sys.stdout)
