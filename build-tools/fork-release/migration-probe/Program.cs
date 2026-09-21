// Binary-reference-only packaging check. Does not build or modify the application.
using System;
using System.Collections.Generic;
using System.Text.Json;
using FluentMigrator;
using FluentMigrator.Runner;
using FluentMigrator.Runner.Generators;
using FluentMigrator.Runner.Initialization;
using FluentMigrator.Runner.Processors;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Logging;

var results = new List<object>();
foreach (var db in new[] { "SQLite", "PostgreSQL" })
{
    var captured = new SqlCapture();
    using var services = new ServiceCollection()
        .AddLogging(b => b.AddProvider(captured).SetMinimumLevel(LogLevel.Trace))
        .AddFluentMigratorCore()
        .Configure<RunnerOptions>(cfg => cfg.IncludeUntaggedMaintenances = true)
        .ConfigureRunner(builder => builder.AddPostgres().AddSQLite()
            .WithGlobalConnectionString(db == "SQLite" ? "Data Source=:memory:" :
                "Host=127.0.0.1;Port=1;Database=packaging_probe;Username=synthetic;Timeout=1")
            .ScanIn(typeof(NzbDrone.Core.Datastore.Migration.Framework.MigrationController).Assembly).For.All())
        .Configure<TypeFilterOptions>(opt => opt.Namespace = "NzbDrone.Core.Datastore.Migration")
        .Configure<ProcessorOptions>(opt => opt.PreviewOnly = true)
        .Configure<SelectingProcessorAccessorOptions>(cfg => cfg.ProcessorId = db)
        .Configure<SelectingGeneratorAccessorOptions>(cfg => cfg.GeneratorId = db)
        .BuildServiceProvider();
    using var scope = services.CreateScope();
    var runner = scope.ServiceProvider.GetRequiredService<IMigrationRunner>();
    var processor = scope.ServiceProvider.GetRequiredService<IProcessorAccessor>().Processor;
    var generator = scope.ServiceProvider.GetRequiredService<IGeneratorAccessor>().Generator;
    var expected = db == "SQLite" ? "SQLite" : "Postgres";
    if (!processor.GetType().FullName.Contains(expected) || !generator.GetType().FullName.Contains(expected))
        throw new Exception("Wrong concrete migration provider");
    // Executes the runner's migration expression path with the real selected SQL
    // processor/generator, but PreviewOnly prevents a PostgreSQL network session.
    runner.Up(new PackagingProbeMigration());
    var sql = captured.Messages.Find(m => m.Contains("CREATE TABLE") && m.Contains("packaging_probe"));
    if (sql == null || !sql.Contains("PRIMARY KEY") || !sql.Contains("NOT NULL"))
        throw new Exception("Concrete processor did not emit expected migration SQL");
    results.Add(new { database = db, runner = runner.GetType().FullName,
        processor = processor.GetType().FullName, generator = generator.GetType().FullName,
        migrationExpressionsExecutedInPreview = true, sql });
}
Console.WriteLine(JsonSerializer.Serialize(results, new JsonSerializerOptions { WriteIndented = true }));

public sealed class SqlCapture : ILoggerProvider, ILogger
{
    public List<string> Messages { get; } = new List<string>();
    public ILogger CreateLogger(string categoryName) => this;
    public bool IsEnabled(LogLevel level) => true;
    public IDisposable BeginScope<TState>(TState state) => null;
    public void Dispose() { }
    public void Log<TState>(LogLevel level, EventId id, TState state, Exception exception,
        Func<TState, Exception, string> formatter) => Messages.Add(formatter(state, exception));
}

[Migration(1)]
public class PackagingProbeMigration : Migration
{
    public override void Up() => Create.Table("packaging_probe").WithColumn("id").AsInt32().PrimaryKey()
        .WithColumn("value").AsString(64).NotNullable();
    public override void Down() => Delete.Table("packaging_probe");
}
