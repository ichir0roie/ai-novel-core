import { execFileSync } from "node:child_process";

// 構築ごとの設定。core は公開リポジトリなので、アカウント・リソースの ID はここに書かず、構築するアカウントの
// SSM パラメータ /novel/deploy/config に JSON で置く(形は infra/aws.example.json)。使い回す既存のリソースの ID が無ければ、
// スタックがそのリソースを作る
export interface DeployConfig {
  // subClaimPrefix は GitHub の OIDC の sub の前半。immutable subject を使うリポジトリは sub が `repo:<owner>@<ID>/<repo>@<ID>` で始まるので、
  // `gh api repos/<owner>/<repo>/actions/oidc/customization/sub` の sub_claim_prefix を置く。無ければ `repo:<repository>`
  github: { repository: string; branch: string; subClaimPrefix?: string };
  existing: {
    vpcId?: string;
    dbInstanceIdentifier?: string;
    bastion?: { instanceId: string; instanceConnectEndpointId: string };
    functionSubnetIds?: string[];
  };
  // 手元で開発する人の、既にある IAM ユーザの名前。あれば、そのユーザに開発に要る権限(踏み台・db・埋め込み)の管理ポリシーを付ける
  developer?: { userName: string };
}

export const parameterPrefix = "/novel";
const deployConfigParameter = `${parameterPrefix}/deploy/config`;

export function loadDeployConfig(): DeployConfig {
  let raw: string;
  try {
    raw = execFileSync("aws", [
      "ssm", "get-parameter", "--name", deployConfigParameter, "--query", "Parameter.Value", "--output", "text",
    ], { encoding: "utf-8", stdio: ["ignore", "pipe", "pipe"] });
  } catch {
    throw new Error(`SSM の ${deployConfigParameter} が読めない。infra/aws.example.json を埋めて置く: `
      + `aws ssm put-parameter --name ${deployConfigParameter} --type String --value file://aws.json`);
  }
  const config = JSON.parse(raw) as DeployConfig;
  if (!config.github?.repository || !config.github?.branch) {
    throw new Error(`${deployConfigParameter} に github.repository と github.branch が要る`);
  }
  config.existing ??= {};
  return config;
}

export interface ExistingDb {
  vpcId: string;
  endpoint: string;
  port: number;
  securityGroupId: string;
  resourceId: string;
  masterSecretArn: string;
}

// CDK には RDS のインスタンスを引く仕組みが無いので、synth のときに AWS CLI で引く
export function describeDbInstance(instanceIdentifier: string): ExistingDb {
  const [instance] = JSON.parse(execFileSync("aws", [
    "rds", "describe-db-instances", "--db-instance-identifier", instanceIdentifier,
    "--query", "DBInstances", "--output", "json",
  ], { encoding: "utf-8" }));
  if (!instance.MasterUserSecret?.SecretArn) {
    throw new Error(`${instanceIdentifier} のマスターのパスワードを RDS の管理(--manage-master-user-password)にしてから使う`);
  }
  return {
    vpcId: instance.DBSubnetGroup.VpcId,
    endpoint: instance.Endpoint.Address,
    port: instance.Endpoint.Port,
    securityGroupId: instance.VpcSecurityGroups[0].VpcSecurityGroupId,
    resourceId: instance.DbiResourceId,
    masterSecretArn: instance.MasterUserSecret.SecretArn,
  };
}

// 意味の近さで探すための埋め込みのモデル(Amazon Bedrock)。python の既定(ai/bedrock/embedder.py)と同じものにする
export const embedding = {
  modelId: "cohere.embed-v4:0",
};

// API のイメージは CI(.github/workflows/deploy-api.yml)が <sha> と main の tag で push する。CDK は main を指すだけで建てない
export const api = {
  functionName: "novel-api",
  repositoryName: "novel-api",
  imageTag: "main",
};

// マイグレーションだけを流す関数。API と同じイメージを、コマンドだけ差し替えて動かす(db/migration_app.py)。
// CI が main へのマージごとに、API より先にイメージを差し替えて呼ぶ
export const migration = {
  functionName: "novel-migrate",
  command: ["python", "-m", "uvicorn", "db.migration_app:app", "--host", "0.0.0.0", "--port", "8080"],
};

export const databaseName = "novel";
// アプリが使う db のロール。行の読み書きだけを許す(infra/sql/novel_app.sql)
export const appDatabaseUser = "novel_app";
// マイグレーションを流す db のロール。表の持ち主(infra/sql/novel_migrator.sql)
export const migrationDatabaseUser = "novel_migrator";
