import { Stack, type StackProps } from "aws-cdk-lib";
import * as iam from "aws-cdk-lib/aws-iam";
import type { Construct } from "constructs";
import { embeddingInvokeStatement } from "./api-stack.js";
import { appDatabaseUser } from "./config.js";
import type { NovelData } from "./data-stack.js";

interface NovelDeveloperStackProps extends StackProps {
  data: NovelData;
  // 構築ごとの設定(SSM の /novel/deploy/config の developer.userName)の、既にある IAM ユーザ
  userName: string;
}

// 手元で開発する人の IAM ユーザに、開発に要る権限だけを管理ポリシーで付ける。ユーザそのものは CDK の外に置いたまま
// (ほかの用途の権限も持ちうるので、作り直したり持ち物にしたりしない)
export class NovelDeveloperStack extends Stack {
  constructor(scope: Construct, id: string, props: NovelDeveloperStackProps) {
    super(scope, id, props);
    const { db, bastion } = props.data;
    const instanceArn = `arn:aws:ec2:${this.region}:${this.account}:instance/${bastion.instanceId}`;

    new iam.ManagedPolicy(this, "Policy", {
      description: "novel development: bastion tunnel, app db user, embedding model",
      users: [iam.User.fromUserName(this, "User", props.userName)],
      statements: [
        new iam.PolicyStatement({
          actions: ["ec2:StartInstances", "ec2:StopInstances", "ec2-instance-connect:SendSSHPublicKey"],
          resources: [instanceArn],
        }),
        new iam.PolicyStatement({
          actions: ["ec2-instance-connect:OpenTunnel"],
          resources: [
            `arn:aws:ec2:${this.region}:${this.account}:instance-connect-endpoint/${bastion.instanceConnectEndpointId}`,
          ],
        }),
        new iam.PolicyStatement({
          actions: ["rds-db:connect"],
          resources: [`arn:aws:rds-db:${this.region}:${this.account}:dbuser:${db.resourceId}/${appDatabaseUser}`],
        }),
        embeddingInvokeStatement(this.region),
      ],
    });
  }
}
