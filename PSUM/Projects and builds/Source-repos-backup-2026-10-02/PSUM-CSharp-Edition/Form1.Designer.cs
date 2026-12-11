#nullable enable

namespace PSUM_CSharp_Edition
{
    partial class Form1
    {
        private System.ComponentModel.IContainer? components;
        private ComboBox batterySelector = null!;
        private Button refreshButton = null!;
        private CheckBox showIdentifiers = null!;
        private Label chargeLabel = null!;
        private ProgressBar chargeBar = null!;
        private Label messageLabel = null!;
        private Label updatedLabel = null!;
        private DataGridView detailsGrid = null!;
        private DataGridViewTextBoxColumn propertyColumn = null!;
        private DataGridViewTextBoxColumn readingColumn = null!;
        private FlowLayoutPanel toolbar = null!;
        private TableLayoutPanel layout = null!;
        private ComboBox refreshInterval = null!;
        private CheckBox recordHistory = null!;
        private Button historyFolderButton = null!;

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                components?.Dispose();
            }
            base.Dispose(disposing);
        }

        #region Windows Form Designer generated code

        private void InitializeComponent()
        {
            System.Windows.Forms.DataGridViewCellStyle detailsCellStyle = new System.Windows.Forms.DataGridViewCellStyle();
            components = new System.ComponentModel.Container();
            batterySelector = new System.Windows.Forms.ComboBox();
            refreshButton = new System.Windows.Forms.Button();
            showIdentifiers = new System.Windows.Forms.CheckBox();
            chargeLabel = new System.Windows.Forms.Label();
            chargeBar = new System.Windows.Forms.ProgressBar();
            messageLabel = new System.Windows.Forms.Label();
            updatedLabel = new System.Windows.Forms.Label();
            detailsGrid = new System.Windows.Forms.DataGridView();
            propertyColumn = new System.Windows.Forms.DataGridViewTextBoxColumn();
            readingColumn = new System.Windows.Forms.DataGridViewTextBoxColumn();
            toolbar = new System.Windows.Forms.FlowLayoutPanel();
            layout = new System.Windows.Forms.TableLayoutPanel();
            refreshInterval = new System.Windows.Forms.ComboBox();
            recordHistory = new System.Windows.Forms.CheckBox();
            historyFolderButton = new System.Windows.Forms.Button();
            ((System.ComponentModel.ISupportInitialize)detailsGrid).BeginInit();
            toolbar.SuspendLayout();
            layout.SuspendLayout();
            SuspendLayout();
            // batterySelector
            batterySelector.AccessibleName = "Battery pack";
            batterySelector.DropDownStyle = System.Windows.Forms.ComboBoxStyle.DropDownList;
            batterySelector.FormattingEnabled = true;
            batterySelector.Location = new System.Drawing.Point(3, 3);
            batterySelector.Name = "batterySelector";
            batterySelector.Size = new System.Drawing.Size(160, 23);
            batterySelector.TabIndex = 0;
            batterySelector.SelectedIndexChanged += BatterySelector_SelectedIndexChanged;
            // refreshButton
            refreshButton.AutoSize = true;
            refreshButton.Location = new System.Drawing.Point(169, 3);
            refreshButton.Name = "refreshButton";
            refreshButton.Size = new System.Drawing.Size(110, 27);
            refreshButton.TabIndex = 1;
            refreshButton.Text = "Refresh (F5)";
            refreshButton.UseVisualStyleBackColor = true;
            refreshButton.Click += RefreshButton_Click;
            // showIdentifiers
            showIdentifiers.AutoSize = true;
            showIdentifiers.Location = new System.Drawing.Point(298, 8);
            showIdentifiers.Margin = new System.Windows.Forms.Padding(16, 8, 3, 3);
            showIdentifiers.Name = "showIdentifiers";
            showIdentifiers.Size = new System.Drawing.Size(112, 19);
            showIdentifiers.TabIndex = 2;
            showIdentifiers.Text = "Show identifiers";
            showIdentifiers.UseVisualStyleBackColor = true;
            showIdentifiers.CheckedChanged += ShowIdentifiers_CheckedChanged;
            // chargeLabel
            chargeLabel.AutoSize = true;
            chargeLabel.Dock = System.Windows.Forms.DockStyle.Fill;
            chargeLabel.Location = new System.Drawing.Point(20, 65);
            chargeLabel.Margin = new System.Windows.Forms.Padding(0, 12, 0, 8);
            chargeLabel.Name = "chargeLabel";
            chargeLabel.Size = new System.Drawing.Size(840, 15);
            chargeLabel.TabIndex = 1;
            chargeLabel.Text = "Battery details";
            // chargeBar
            chargeBar.AccessibleName = "Charge remaining";
            chargeBar.Dock = System.Windows.Forms.DockStyle.Fill;
            chargeBar.Location = new System.Drawing.Point(20, 88);
            chargeBar.Margin = new System.Windows.Forms.Padding(0, 0, 0, 12);
            chargeBar.Name = "chargeBar";
            chargeBar.Size = new System.Drawing.Size(840, 12);
            chargeBar.TabIndex = 2;
            // messageLabel
            messageLabel.AutoSize = true;
            messageLabel.Dock = System.Windows.Forms.DockStyle.Fill;
            messageLabel.Location = new System.Drawing.Point(20, 112);
            messageLabel.Margin = new System.Windows.Forms.Padding(0);
            messageLabel.Name = "messageLabel";
            messageLabel.Padding = new System.Windows.Forms.Padding(0, 8, 0, 8);
            messageLabel.Size = new System.Drawing.Size(840, 31);
            messageLabel.TabIndex = 3;
            messageLabel.Text = "Battery readings load when the application starts.";
            // updatedLabel
            updatedLabel.AutoSize = true;
            updatedLabel.Dock = System.Windows.Forms.DockStyle.Fill;
            updatedLabel.Location = new System.Drawing.Point(20, 679);
            updatedLabel.Margin = new System.Windows.Forms.Padding(0);
            updatedLabel.Name = "updatedLabel";
            updatedLabel.Padding = new System.Windows.Forms.Padding(0, 6, 0, 0);
            updatedLabel.Size = new System.Drawing.Size(840, 21);
            updatedLabel.TabIndex = 5;
            updatedLabel.Text = "Not yet refreshed";
            // detailsGrid
            detailsGrid.AccessibleName = "Battery details";
            detailsGrid.AllowUserToAddRows = false;
            detailsGrid.AllowUserToDeleteRows = false;
            detailsGrid.AllowUserToResizeRows = false;
            detailsGrid.AutoSizeColumnsMode = System.Windows.Forms.DataGridViewAutoSizeColumnsMode.Fill;
            detailsGrid.AutoSizeRowsMode = System.Windows.Forms.DataGridViewAutoSizeRowsMode.AllCells;
            detailsGrid.BackgroundColor = System.Drawing.SystemColors.Window;
            detailsGrid.BorderStyle = System.Windows.Forms.BorderStyle.FixedSingle;
            detailsGrid.ClipboardCopyMode = System.Windows.Forms.DataGridViewClipboardCopyMode.EnableWithoutHeaderText;
            detailsGrid.ColumnHeadersHeightSizeMode = System.Windows.Forms.DataGridViewColumnHeadersHeightSizeMode.AutoSize;
            detailsGrid.Columns.AddRange(new System.Windows.Forms.DataGridViewColumn[] { propertyColumn, readingColumn });
            detailsCellStyle.Padding = new System.Windows.Forms.Padding(6);
            detailsCellStyle.WrapMode = System.Windows.Forms.DataGridViewTriState.True;
            detailsGrid.DefaultCellStyle = detailsCellStyle;
            detailsGrid.Dock = System.Windows.Forms.DockStyle.Fill;
            detailsGrid.Location = new System.Drawing.Point(23, 146);
            detailsGrid.MultiSelect = false;
            detailsGrid.Name = "detailsGrid";
            detailsGrid.ReadOnly = true;
            detailsGrid.RowHeadersVisible = false;
            detailsGrid.SelectionMode = System.Windows.Forms.DataGridViewSelectionMode.FullRowSelect;
            detailsGrid.Size = new System.Drawing.Size(834, 530);
            detailsGrid.TabIndex = 4;
            // propertyColumn
            propertyColumn.FillWeight = 45F;
            propertyColumn.HeaderText = "Battery property";
            propertyColumn.Name = "propertyColumn";
            propertyColumn.ReadOnly = true;
            propertyColumn.SortMode = System.Windows.Forms.DataGridViewColumnSortMode.NotSortable;
            // readingColumn
            readingColumn.FillWeight = 55F;
            readingColumn.HeaderText = "Reading";
            readingColumn.Name = "readingColumn";
            readingColumn.ReadOnly = true;
            readingColumn.SortMode = System.Windows.Forms.DataGridViewColumnSortMode.NotSortable;
            // toolbar
            refreshInterval.Name = "refreshInterval";
            refreshInterval.AccessibleName = "Automatic refresh interval";
            refreshInterval.DropDownStyle = System.Windows.Forms.ComboBoxStyle.DropDownList;
            refreshInterval.Size = new System.Drawing.Size(150, 23);
            refreshInterval.Items.AddRange(new object[] { "Refresh: manual", "Refresh: 15 seconds", "Refresh: 30 seconds", "Refresh: 1 minute", "Refresh: 5 minutes" });
            refreshInterval.TabIndex = 3;
            refreshInterval.SelectedIndexChanged += MonitoringSettings_Changed;
            recordHistory.Name = "recordHistory";
            recordHistory.Text = "Save history";
            recordHistory.AutoSize = true;
            recordHistory.TabIndex = 4;
            recordHistory.Margin = new System.Windows.Forms.Padding(3, 8, 3, 3);
            recordHistory.CheckedChanged += MonitoringSettings_Changed;
            historyFolderButton.Name = "historyFolderButton";
            historyFolderButton.Text = "History folder";
            historyFolderButton.AutoSize = true;
            historyFolderButton.Size = new System.Drawing.Size(100, 27);
            historyFolderButton.TabIndex = 5;
            historyFolderButton.Click += HistoryFolderButton_Click;
            toolbar.AutoSize = true;
            toolbar.AutoSizeMode = System.Windows.Forms.AutoSizeMode.GrowAndShrink;
            toolbar.Controls.Add(batterySelector);
            toolbar.Controls.Add(refreshButton);
            toolbar.Controls.Add(showIdentifiers);
            toolbar.Controls.Add(refreshInterval);
            toolbar.Controls.Add(recordHistory);
            toolbar.Controls.Add(historyFolderButton);
            toolbar.Dock = System.Windows.Forms.DockStyle.Fill;
            toolbar.Location = new System.Drawing.Point(20, 20);
            toolbar.Margin = new System.Windows.Forms.Padding(0);
            toolbar.Name = "toolbar";
            toolbar.Size = new System.Drawing.Size(840, 33);
            toolbar.TabIndex = 0;
            // layout
            layout.ColumnCount = 1;
            layout.ColumnStyles.Add(new System.Windows.Forms.ColumnStyle(System.Windows.Forms.SizeType.Percent, 100F));
            layout.Controls.Add(toolbar, 0, 0);
            layout.Controls.Add(chargeLabel, 0, 1);
            layout.Controls.Add(chargeBar, 0, 2);
            layout.Controls.Add(messageLabel, 0, 3);
            layout.Controls.Add(detailsGrid, 0, 4);
            layout.Controls.Add(updatedLabel, 0, 5);
            layout.Dock = System.Windows.Forms.DockStyle.Fill;
            layout.Location = new System.Drawing.Point(0, 0);
            layout.Name = "layout";
            layout.Padding = new System.Windows.Forms.Padding(20);
            layout.RowCount = 6;
            layout.RowStyles.Add(new System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.AutoSize));
            layout.RowStyles.Add(new System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.AutoSize));
            layout.RowStyles.Add(new System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.Absolute, 24F));
            layout.RowStyles.Add(new System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.AutoSize));
            layout.RowStyles.Add(new System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.Percent, 100F));
            layout.RowStyles.Add(new System.Windows.Forms.RowStyle(System.Windows.Forms.SizeType.AutoSize));
            layout.Size = new System.Drawing.Size(880, 720);
            layout.TabIndex = 0;
            // Form1
            AutoScaleDimensions = new System.Drawing.SizeF(7F, 15F);
            AutoScaleMode = System.Windows.Forms.AutoScaleMode.Font;
            ClientSize = new System.Drawing.Size(880, 720);
            Controls.Add(layout);
            MinimumSize = new System.Drawing.Size(640, 480);
            Name = "Form1";
            StartPosition = System.Windows.Forms.FormStartPosition.CenterScreen;
            Text = "PowerSimple Utility Management C# Edition";
            Shown += Form1_Shown;
            ((System.ComponentModel.ISupportInitialize)detailsGrid).EndInit();
            toolbar.ResumeLayout(false);
            toolbar.PerformLayout();
            layout.ResumeLayout(false);
            layout.PerformLayout();
            ResumeLayout(false);
        }

        #endregion
    }
}
