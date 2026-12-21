# 2. Build your first workflow

[← Find your way around](01-find-your-way-around.md) · [User guide](README.md) · Next: [Run and inspect results →](03-run-and-inspect.md)

In about two minutes you'll find Victoria's fatal road crashes and see them on a map. It's the same workflow the [walkthrough video](https://youtu.be/hj0xfLBPFTc) starts with.

## 1. Add a Read Table
1. In the palette, find **Read Table** under **Sources** and drag it onto the canvas. Its settings panel opens.
2. Click **Table** and start typing, for example `geocanvas` or `crashes`. The list shows the tables you can read, a description of each, and how each stores its geometry: **GEOMETRY**, **lon / lat** or **WKT**.
3. Pick `vic_road_crashes`.

![Read Table's table search listing the demo tables and how each stores its geometry](images/guide/add-read-table.webp)

You don't need to tell GeoCanvas where the geometry is: **Read Table** finds it. The red **1 issue** badge on the new box just means its table hasn't been chosen yet.

## 2. Add a Test Condition and connect it
1. Drag **Test Condition** (under **Filters and routing**) onto the canvas, to the right of the Read Table.
2. Drag from the Read Table's **Features** output, the dot on its right edge, to the Test Condition's **Features** input, the dot on its left edge. A connection appears.

## 3. Write the condition
1. Click the Test Condition to open its settings.
2. In **Condition**, start typing `sev`. GeoCanvas suggests matching attributes from the input. Click **severity**.
3. Finish the condition so it reads `severity = 'Fatal accident'` and press ++enter++.

![The Condition box suggesting the severity attribute as you type](images/guide/condition-hints.webp)

Text values go in single quotes, and they must match exactly, capitals included. [Settings and expressions](04-settings-and-expressions.md) has more patterns.

## 4. Run it
Press **Run** in the top right. GeoCanvas sends the workflow to your SQL warehouse and counts the features at every port: about 188,000 crashes go in, and 3,133 leave by **Passed**.

![The two connected transformers after Run, with counts on every port and on the connection](images/guide/run-counts.webp)

## 5. Look at the result
Click **Passed** on the Test Condition. The inspector below the canvas shows the fatal crashes on the map.

That's a complete workflow. Next, see what else the inspector can show you: [Run and inspect results](03-run-and-inspect.md).

## Good to know
- **Nothing is changed in your data.** Reading, filtering and running never alter a table. Only [Write Table](transformers/write_table.md) writes, and only when you ask it to.
- **Undo is always there:** ++ctrl+z++ or ++cmd+z++, or the **Undo** button on the canvas.
- **Lost a box off screen?** The zoom controls at the bottom left of the canvas include *fit view*.
