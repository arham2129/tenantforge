const c = require("aws-cdk-lib");
const {
  aws_ec2: ec2,
  aws_ecs: ecs,
  aws_rds: rds,
  aws_elasticloadbalancingv2: elb,
  aws_secretsmanager: sm,
  aws_cloudfront: cf,
  aws_cloudfront_origins: origins,
  aws_s3: s3,
  aws_s3_deployment: deploy,
  aws_logs: logs,
  aws_cloudwatch: cw,
  aws_route53: dns,
  aws_route53_targets: targets,
  aws_certificatemanager: acm,
} = c;
const app = new c.App();
const stack = new c.Stack(app, "TenantForge");
const value = (key, fallback) => process.env[key] || fallback;
const zoneName = value("ZONE_NAME", "example.org");
const host = "tf-origin." + zoneName;
const zone = dns.HostedZone.fromHostedZoneAttributes(stack, "Zone", {
  hostedZoneId: value("ZONE_ID", "ZEXAMPLE"),
  zoneName,
});
const cert = new acm.Certificate(stack, "OriginTLS", {
  domainName: host,
  validation: acm.CertificateValidation.fromDns(zone),
});
const vpc = new ec2.Vpc(stack, "Network", { maxAzs: 2, natGateways: 1 });
const cluster = new ecs.Cluster(stack, "Cluster", { vpc });
const db = new rds.DatabaseInstance(stack, "Database", {
  vpc,
  engine: rds.DatabaseInstanceEngine.postgres({
    version: rds.PostgresEngineVersion.VER_17,
  }),
  instanceType: new ec2.InstanceType("t4g.micro"),
  databaseName: "tenantforge",
  credentials: rds.Credentials.fromGeneratedSecret("tf_owner"),
  storageEncrypted: true,
  allocatedStorage: 20,
  backupRetention: c.Duration.days(7),
  deletionProtection: true,
  publiclyAccessible: false,
  removalPolicy: c.RemovalPolicy.SNAPSHOT,
});
const password = new sm.Secret(stack, "RuntimePassword", {
  generateSecretString: { excludePunctuation: true },
});
const config = sm.Secret.fromSecretNameV2(
  stack,
  "Settings",
  "tenantforge/config",
);
const alb = new elb.ApplicationLoadBalancer(stack, "Origin", {
  internetFacing: true,
  vpc,
});
new dns.ARecord(stack, "OriginDns", {
  zone,
  recordName: "tf-origin",
  target: dns.RecordTarget.fromAlias(new targets.LoadBalancerTarget(alb)),
});
const listener = alb.addListener("HTTPS", {
  port: 443,
  certificates: [cert],
  defaultAction: elb.ListenerAction.fixedResponse(403),
});
const store = new s3.Bucket(stack, "UI", {
  blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
  enforceSSL: true,
});
const edge = new cf.Distribution(stack, "Edge", {
  defaultRootObject: "index.html",
  defaultBehavior: {
    origin: origins.S3BucketOrigin.withOriginAccessControl(store),
    viewerProtocolPolicy: cf.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
    responseHeadersPolicy: cf.ResponseHeadersPolicy.SECURITY_HEADERS,
  },
  additionalBehaviors: {
    "/api/*": {
      origin: new origins.HttpOrigin(host, {
        protocolPolicy: cf.OriginProtocolPolicy.HTTPS_ONLY,
        customHeaders: {
          "X-Origin-Key": value("ORIGIN_KEY", "for-synthesis-only"),
        },
      }),
      allowedMethods: cf.AllowedMethods.ALLOW_ALL,
      cachePolicy: cf.CachePolicy.CACHING_DISABLED,
      originRequestPolicy: cf.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
      viewerProtocolPolicy: cf.ViewerProtocolPolicy.HTTPS_ONLY,
    },
  },
});
const image = ecs.ContainerImage.fromAsset("../", {
  exclude: [
    ".local",
    ".venv",
    ".git",
    "node_modules",
    "ops",
    "dist",
    "docs",
    "**/__pycache__",
    ".env*",
    ".pytest_cache",
    ".ruff_cache",
  ],
  ignoreMode: c.IgnoreMode.GLOB,
});
const group = new logs.LogGroup(stack, "Logs", {
  retention: logs.RetentionDays.ONE_MONTH,
});
const credentials = { PG_PASS: ecs.Secret.fromSecretsManager(password) };
const secrets = { ...credentials };
for (const name of [
  "SMTP_HOST",
  "SMTP_USER",
  "SMTP_FROM",
  "SMTP_PASSWORD",
  "TF_MAIL_KEY",
  "STRIPE_SECRET_KEY",
  "STRIPE_WEBHOOK_SECRET",
  "STRIPE_PRICE_ID",
  "OIDC_ISSUER",
  "OIDC_CLIENT_ID",
  "OIDC_CLIENT_SECRET",
  "TF_STATE_SECRET",
])
  secrets[name] = ecs.Secret.fromSecretsManager(config, name);
const environment = {
  PG_HOST: db.dbInstanceEndpointAddress,
  TF_SECURE: "1",
  APP_URL: "https://" + edge.distributionDomainName,
  OIDC_CALLBACK:
    "https://" + edge.distributionDomainName + "/api/auth/callback",
};
function service(id, worker) {
  const task = new ecs.FargateTaskDefinition(stack, id + "Task", {
    cpu: 512,
    memoryLimitMiB: 1024,
  });
  const logging = ecs.LogDrivers.awsLogs({ streamPrefix: id, logGroup: group });
  const init = task.addContainer("Migrate", {
    image,
    essential: false,
    command: ["python", "-m", "app.bootstrap"],
    logging,
    environment: { PG_HOST: environment.PG_HOST },
    secrets: {
      ...credentials,
      PG_OWNER_PASSWORD: ecs.Secret.fromSecretsManager(db.secret, "password"),
    },
  });
  const run = task.addContainer(id, {
    image,
    logging,
    environment: { ...environment, TF_API_ONLY: worker ? "0" : "1" },
    secrets,
    ...(worker
      ? { command: ["python", "-m", "app.worker"] }
      : { portMappings: [{ containerPort: 8000 }] }),
  });
  run.addContainerDependencies({
    container: init,
    condition: ecs.ContainerDependencyCondition.SUCCESS,
  });
  task.defaultContainer = run;
  const svc = new ecs.FargateService(stack, id, {
    cluster,
    taskDefinition: task,
    desiredCount: worker ? 1 : 2,
    circuitBreaker: { rollback: true },
    minHealthyPercent: 100,
    maxHealthyPercent: worker ? 200 : 150,
    vpcSubnets: { subnetType: ec2.SubnetType.PRIVATE_WITH_EGRESS },
  });
  db.connections.allowDefaultPortFrom(svc);
  return svc;
}
const api = service("Api", false);
const worker = service("Mail", true);
const tg = listener.addTargets("ApiTargets", {
  port: 8000,
  protocol: elb.ApplicationProtocol.HTTP,
  targets: [api],
  conditions: [
    elb.ListenerCondition.httpHeader("X-Origin-Key", [
      value("ORIGIN_KEY", "for-synthesis-only"),
    ]),
  ],
  priority: 1,
  healthCheck: { path: "/api/ready", healthyThresholdCount: 2 },
  deregistrationDelay: c.Duration.seconds(20),
});
const ui = new deploy.BucketDeployment(stack, "Publish", {
  sources: [deploy.Source.asset("../dist")],
  destinationBucket: store,
  distribution: edge,
  distributionPaths: ["/*"],
  prune: false,
});
ui.node.addDependency(api);
const topic = new c.aws_sns.Topic(stack, "Alerts");
if (process.env.ALERT_EMAIL)
  topic.addSubscription(
    new c.aws_sns_subscriptions.EmailSubscription(process.env.ALERT_EMAIL),
  );
function alarm(id, metric, threshold) {
  const a = new cw.Alarm(stack, id, {
    metric,
    threshold,
    evaluationPeriods: 2,
    treatMissingData: cw.TreatMissingData.NOT_BREACHING,
  });
  a.addAlarmAction(new c.aws_cloudwatch_actions.SnsAction(topic));
}
alarm(
  "ServerErrors",
  tg.metrics.httpCodeTarget(elb.HttpCodeTarget.TARGET_5XX_COUNT, {
    period: c.Duration.minutes(1),
  }),
  3,
);
alarm("Unhealthy", tg.metrics.unhealthyHostCount(), 1);
const filter = new logs.MetricFilter(stack, "QueueFailures", {
  logGroup: group,
  metricNamespace: "TenantForge",
  metricName: "MailQueueAlarm",
  filterPattern: logs.FilterPattern.literal("QUEUE_ALARM"),
  metricValue: "1",
});
alarm("MailFailures", filter.metric({ statistic: "sum" }), 1);
new c.CfnOutput(stack, "URL", {
  value: "https://" + edge.distributionDomainName,
});
new c.CfnOutput(stack, "DatabaseId", { value: db.instanceIdentifier });
if (process.env.ALERT_EMAIL)
  new c.aws_budgets.CfnBudget(stack, "Budget", {
    budget: {
      budgetType: "COST",
      timeUnit: "MONTHLY",
      budgetLimit: { amount: 100, unit: "USD" },
    },
    notificationsWithSubscribers: [
      {
        notification: {
          comparisonOperator: "GREATER_THAN",
          notificationType: "ACTUAL",
          threshold: 80,
          thresholdType: "PERCENTAGE",
        },
        subscribers: [
          { subscriptionType: "EMAIL", address: process.env.ALERT_EMAIL },
        ],
      },
    ],
  });
app.synth();
