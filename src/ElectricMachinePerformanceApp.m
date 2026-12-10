function app = ElectricMachinePerformanceApp
%ELECTRICMACHINEPERFORMANCEAPP Open the interactive machine performance app.

ScriptDirectory = fileparts(mfilename('fullpath'));
ProjectRoot = fileparts(ScriptDirectory);
DataDirectory = fullfile(ProjectRoot,'data','maxwell');
OutputDirectory = fullfile(ProjectRoot,'maps-generated');

app = uifigure(...
    'Name','Electric Machine Performance',...
    'Position',[100 100 1220 800]);

MainLayout = uigridlayout(app,[1 2]);
MainLayout.ColumnWidth = {460,'1x'};
MainLayout.Padding = [10 10 10 10];
MainLayout.ColumnSpacing = 10;

InputPanel = uipanel(MainLayout,'Title','Inputs and Parameters');
InputLayout = uigridlayout(InputPanel,[2 1]);
InputLayout.RowHeight = {'1x',42};
InputLayout.Padding = [8 8 8 8];

InputTabs = uitabgroup(InputLayout);
ParameterTab = uitab(InputTabs,'Title','Parameters');
FileTab = uitab(InputTabs,'Title','CSV Files');

ParameterLayout = uigridlayout(ParameterTab,[16 2]);
ParameterLayout.ColumnWidth = {205,'1x'};
ParameterLayout.RowHeight = repmat({30},1,16);
ParameterLayout.Padding = [10 10 10 10];
ParameterLayout.RowSpacing = 4;

Inputs = struct;
Inputs.IPeakLimit = addNumericRow(1,'Peak current limit [A]',190);
Inputs.IfLimit = addNumericRow(2,'Field current limit [A]',6.4);
Inputs.Vdc = addNumericRow(3,'DC bus voltage [V]',750);
Inputs.Rs = addNumericRow(4,'Stator resistance [Ohm]',40.9e-3);
Inputs.Rf = addNumericRow(5,'Field resistance [Ohm]',11.48);
Inputs.PolePairs = addNumericRow(6,'Pole pairs',4);
Inputs.ReferenceSpeedRPM = addNumericRow(7,'Reference speed [rpm]',2500);
Inputs.SpeedMin = addNumericRow(8,'Minimum speed [rpm]',0);
Inputs.SpeedMax = addNumericRow(9,'Maximum speed [rpm]',5000);
Inputs.SpeedStep = addNumericRow(10,'Speed step [rpm]',250);
Inputs.TorqueStep = addNumericRow(11,'Torque step [Nm]',5);
Inputs.CoreLossTimeMin = addNumericRow(12,'Core loss start time [s]',5);
Inputs.CoreLossTimeMax = addNumericRow(13,'Core loss end time [s]',6);
Inputs.EfficiencySmoothingFraction = addNumericRow(14,...
    'Efficiency smoothing [intervals]',0.5);

IncludeGenerator = uicheckbox(ParameterLayout,...
    'Text','Include generator operating points',...
    'Value',false);
IncludeGenerator.Layout.Row = 15;
IncludeGenerator.Layout.Column = [1 2];
SaveResults = uicheckbox(ParameterLayout,...
    'Text','Save output CSV files',...
    'Value',true);
SaveResults.Layout.Row = 16;
SaveResults.Layout.Column = [1 2];

FileLayout = uigridlayout(FileTab,[4 3]);
FileLayout.ColumnWidth = {105,'1x',78};
FileLayout.RowHeight = {34,34,34,34};
FileLayout.Padding = [10 10 10 10];
FileLayout.RowSpacing = 10;

FluxMapFile = addPathRow(1,'Flux map',fullfile(DataDirectory,'FluxMap.csv'),...
    'Select FluxMap.csv');
TorqueMapFile = addPathRow(2,'Torque map',fullfile(DataDirectory,'TorqueMap.csv'),...
    'Select TorqueMap.csv');
CoreLossMapFile = addPathRow(3,'Core loss map',fullfile(DataDirectory,'CoreLossMap.csv'),...
    'Select CoreLossMap.csv');
OutputDirectoryField = addPathRow(4,'Output folder',OutputDirectory,...
    'Select output folder');

RunButton = uibutton(InputLayout,...
    'Text','Run calculation',...
    'FontWeight','bold',...
    'ButtonPushedFcn',@runAnalysis);
RunButton.Layout.Row = 2;

ResultsPanel = uipanel(MainLayout,'Title','Plots and Results');
ResultsLayout = uigridlayout(ResultsPanel,[4 1]);
ResultsLayout.RowHeight = {46,150,'1x',38};
ResultsLayout.Padding = [10 10 10 10];

PresetLayout = uigridlayout(ResultsLayout,[1 2]);
PresetLayout.ColumnWidth = {90,'1x'};
uilabel(PresetLayout,'Text','Chart preset');
Preset = uidropdown(PresetLayout,...
    'Items',{'Overview','All plots','Limits and operating points','Custom'},...
    'Value','Overview',...
    'ValueChangedFcn',@applyPreset);

ChartLayout = uigridlayout(ResultsLayout,[2 2]);
ChartLayout.RowHeight = {'1x','1x'};
ChartLayout.ColumnWidth = {'1x','1x'};
PlotMaximumTorque = uicheckbox(ChartLayout,...
    'Text','Maximum torque operating points',...
    'Value',false,...
    'ValueChangedFcn',@markCustom);
PlotTorqueSpeed = uicheckbox(ChartLayout,...
    'Text','Maximum torque vs. speed',...
    'Value',true,...
    'ValueChangedFcn',@markCustom);
PlotOperatingPoints = uicheckbox(ChartLayout,...
    'Text','Operating points in Id-Iq plane',...
    'Value',false,...
    'ValueChangedFcn',@markCustom);
PlotEfficiency = uicheckbox(ChartLayout,...
    'Text','Efficiency map',...
    'Value',true,...
    'ValueChangedFcn',@markCustom);

ResultsTable = uitable(ResultsLayout);
ResultsTable.ColumnSortable = true;
ResultsTable.ColumnName = {'SpeedRPM','Torque','IfRef','IdRef','IqRef',...
    'TotalLoss','VoltagePeak'};
Status = uilabel(ResultsLayout,...
    'Text','Ready.',...
    'WordWrap','on');

    function Field = addNumericRow(Row,Caption,Value)
        Label = uilabel(ParameterLayout,'Text',Caption);
        Label.Layout.Row = Row;
        Label.Layout.Column = 1;
        Field = uieditfield(ParameterLayout,'numeric','Value',Value);
        Field.Layout.Row = Row;
        Field.Layout.Column = 2;
    end

    function Field = addPathRow(Row,Caption,Value,DialogTitle)
        Label = uilabel(FileLayout,'Text',Caption);
        Label.Layout.Row = Row;
        Label.Layout.Column = 1;
        Field = uieditfield(FileLayout,'text','Value',Value);
        Field.Layout.Row = Row;
        Field.Layout.Column = 2;
        BrowseButton = uibutton(FileLayout,...
            'Text','Browse...',...
            'ButtonPushedFcn',@browsePath);
        BrowseButton.Layout.Row = Row;
        BrowseButton.Layout.Column = 3;

        function browsePath(~,~)
            if Row == 4
                SelectedDirectory = uigetdir(Field.Value,DialogTitle);
                if ~isequal(SelectedDirectory,0)
                    Field.Value = SelectedDirectory;
                end
                return
            end

            [SelectedFile,SelectedDirectory] = uigetfile(...
                {'*.csv','CSV files (*.csv)'},DialogTitle,Field.Value);
            if ~isequal(SelectedFile,0)
                Field.Value = fullfile(SelectedDirectory,SelectedFile);
            end
        end
    end

    function markCustom(~,~)
        Preset.Value = 'Custom';
    end

    function applyPreset(~,~)
        switch Preset.Value
            case 'Overview'
                PlotMaximumTorque.Value = false;
                PlotTorqueSpeed.Value = true;
                PlotOperatingPoints.Value = false;
                PlotEfficiency.Value = true;
            case 'All plots'
                PlotMaximumTorque.Value = true;
                PlotTorqueSpeed.Value = true;
                PlotOperatingPoints.Value = true;
                PlotEfficiency.Value = true;
            case 'Limits and operating points'
                PlotMaximumTorque.Value = true;
                PlotTorqueSpeed.Value = false;
                PlotOperatingPoints.Value = true;
                PlotEfficiency.Value = false;
        end
    end

    function runAnalysis(~,~)
        RunButton.Enable = 'off';
        Status.Text = 'Calculation in progress...';
        drawnow

        Configuration = struct(...
            'Vdc',Inputs.Vdc.Value,...
            'Rs',Inputs.Rs.Value,...
            'Rf',Inputs.Rf.Value,...
            'PolePairs',Inputs.PolePairs.Value,...
            'ReferenceSpeedRPM',Inputs.ReferenceSpeedRPM.Value,...
            'SpeedMin',Inputs.SpeedMin.Value,...
            'SpeedMax',Inputs.SpeedMax.Value,...
            'SpeedStep',Inputs.SpeedStep.Value,...
            'IncludeGenerator',IncludeGenerator.Value,...
            'EfficiencySmoothingFraction',Inputs.EfficiencySmoothingFraction.Value,...
            'TorqueStep',Inputs.TorqueStep.Value,...
            'CoreLossTimeMin',Inputs.CoreLossTimeMin.Value,...
            'CoreLossTimeMax',Inputs.CoreLossTimeMax.Value,...
            'FluxMapFile',FluxMapFile.Value,...
            'TorqueMapFile',TorqueMapFile.Value,...
            'CoreLossMapFile',CoreLossMapFile.Value,...
            'OutputDirectory',OutputDirectoryField.Value,...
            'PlotMaximumTorque',PlotMaximumTorque.Value,...
            'PlotTorqueSpeed',PlotTorqueSpeed.Value,...
            'PlotOperatingPoints',PlotOperatingPoints.Value,...
            'PlotEfficiency',PlotEfficiency.Value);

        try
            [~,OperatingPoints] = ElectricMachinePerformance(...
                Inputs.IPeakLimit.Value,...
                Inputs.IfLimit.Value,...
                true,...
                PlotEfficiency.Value,...
                SaveResults.Value,...
                Configuration);
            ResultsTable.Data = OperatingPoints;
            Status.Text = sprintf(...
                'Completed: %d operating points calculated.',...
                height(OperatingPoints));
        catch Error
            Status.Text = 'Calculation failed.';
            uialert(app,...
                getReport(Error,'basic','hyperlinks','off'),...
                'Calculation Error');
        end

        RunButton.Enable = 'on';
    end
end
